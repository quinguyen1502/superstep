import { expect, test, type Locator, type Page, type TestInfo } from '@playwright/test'
import { N, newWorkflow, signIn } from './helpers'
import vi from '../src/locales/vi.json' with { type: 'json' }

test.use({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 })

async function pick(page: Page, trigger: Locator, optionName: string) {
  await trigger.click()
  await page.getByRole('option', { name: optionName }).click()
}

async function capture(page: Page, testInfo: TestInfo, name: string) {
  const path = testInfo.outputPath(`${name}.png`)
  await page.screenshot({ path, animations: 'disabled' })
  await testInfo.attach(name, { path, contentType: 'image/png' })
}

test('reuses one Storage file across two workflows, enforces grants, and handles revocation', async ({ page, browser }, testInfo) => {
  await page.addInitScript(() => {
    localStorage.setItem('lang', 'en')
    localStorage.setItem('theme', 'light')
  })
  await page.goto('/login')
  const headers = { Authorization: `Bearer ${await signIn(page, 'admin@example.com', 'admin123')}` }

  const collectionName = `Workflow docs ${Date.now().toString(36)}`
  const created = await page.request.post('/api/storage/collections', {
    headers,
    data: { name: collectionName },
  })
  expect(created.ok()).toBeTruthy()
  const cid = (await created.json()).data.id as string

  const filename = 'quarterly-report.csv'
  const uploaded = await page.request.post(`/api/storage/collections/${cid}/files`, {
    headers: {
      ...headers,
      'X-File-Name': encodeURIComponent(filename),
      'Content-Type': 'text/csv',
    },
    data: Buffer.from('region,total\nNorth,42\n'),
  })
  expect(uploaded.ok()).toBeTruthy()
  const fileId = (await uploaded.json()).data.id as string

  const notesName = 'meeting-notes.txt'
  const uploadedNotes = await page.request.post(`/api/storage/collections/${cid}/files`, {
    headers: {
      ...headers,
      'X-File-Name': encodeURIComponent(notesName),
      'Content-Type': 'text/plain',
    },
    data: Buffer.from('Action items:\n- Verify storage workflow read permissions\n'),
  })
  expect(uploadedNotes.ok()).toBeTruthy()

  const configName = 'workflow-config.json'
  const uploadedConfig = await page.request.post(`/api/storage/collections/${cid}/files`, {
    headers: {
      ...headers,
      'X-File-Name': encodeURIComponent(configName),
      'Content-Type': 'application/json',
    },
    data: Buffer.from('{"model":"gpt-4o-mini","max_kb":64}\n'),
  })
  expect(uploadedConfig.ok()).toBeTruthy()

  await page.goto(`/storage/${cid}`)
  await expect(page.getByRole('row').filter({ hasText: filename })).toBeVisible()
  await expect(page.getByRole('row').filter({ hasText: notesName })).toBeVisible()
  await expect(page.getByRole('row').filter({ hasText: configName })).toBeVisible()
  await capture(page, testInfo, 'storage-files-list-en-light-desktop')

  await page.getByRole('button', { name: 'Upload file' }).first().click()
  const uploadDialog = page.getByRole('dialog', { name: 'Upload file' })
  await expect(uploadDialog).toBeVisible()
  await capture(page, testInfo, 'storage-upload-dialog-en-light-desktop')
  await page.keyboard.press('Escape')
  await expect(uploadDialog).toHaveCount(0)

  await page.getByRole('button', { name: `Preview ${filename}` }).click()
  const previewDialog = page.getByRole('dialog', { name: filename })
  await expect(previewDialog.getByRole('cell', { name: 'North' })).toBeVisible()
  await capture(page, testInfo, 'storage-preview-csv-en-light-desktop')
  await page.keyboard.press('Escape')
  await expect(previewDialog).toHaveCount(0)

  await page.getByRole('button', { name: 'Grid' }).click()
  await expect(page.getByRole('button', { name: filename, exact: true })).toBeVisible()
  await capture(page, testInfo, 'storage-files-grid-en-light-desktop')
  await page.getByRole('button', { name: 'List' }).click()

  const suffix = Date.now().toString(36)
  const workflowName = `Storage static reader ${suffix}`
  const workflowTwoName = `Storage input reader ${suffix}`
  const wid = await newWorkflow(page, headers, {
    name: workflowName,
    state: [
      { name: 'message', type: 'string' },
      { name: 'answer', type: 'string' },
    ],
    nodes: [
      N('s', 'start', 40),
      N('llm', 'llm', 300, {
        label: 'Reader',
        model: 'gpt-4o-mini',
        prompt: '{{state.message}}',
        output_field: 'answer',
      }),
      N('e', 'end', 560),
    ],
    edges: [
      { id: 'e1', source: 's', target: 'llm' },
      { id: 'e2', source: 'llm', target: 'e' },
    ],
  })
  const wid2 = await newWorkflow(page, headers, {
    name: workflowTwoName,
    state: [
      { name: 'message', type: 'string' },
      { name: 'doc_id', type: 'string' },
      { name: 'answer', type: 'string' },
    ],
    nodes: [
      N('s', 'start', 40),
      N('llm', 'llm', 300, {
        label: 'Dynamic reader',
        model: 'gpt-4o-mini',
        prompt: '{{state.message}}',
        output_field: 'answer',
      }),
      N('e', 'end', 560),
    ],
    edges: [
      { id: 'e1', source: 's', target: 'llm' },
      { id: 'e2', source: 'llm', target: 'e' },
    ],
  })

  await page.goto(`/workflows/${wid}`)
  await page.locator('.react-flow__node[data-id="llm"]').click()
  await page.locator('#config-tab-settings').click()

  await page.locator('#llm-storage-enabled').click()
  await pick(page, page.locator('#llm-storage-collection'), collectionName)
  await expect(page.getByText('This workflow does not have read access to the selected collection yet.')).toBeVisible()
  const grantLink = page.getByRole('link', { name: 'Grant access' })
  await expect(grantLink).toHaveAttribute('href', `/storage/${cid}?tab=access&workflow=${wid}`)
  await page.locator('#llm-storage').scrollIntoViewIfNeeded()
  await capture(page, testInfo, 'storage-workflow-grant-missing-en-light-desktop')
  await page.locator('#save-btn').click()
  await expect(page.locator('#unsaved-badge')).toHaveCount(0)

  await page.goto(`/storage/${cid}?tab=access&workflow=${wid}`)
  await expect(page.getByRole('tab', { name: 'Workflow access' })).toHaveAttribute('aria-selected', 'true')
  await page.getByRole('button', { name: 'Grant read access' }).click()
  await expect(page.locator('.rounded-md').filter({ hasText: workflowName })).toBeVisible()
  await capture(page, testInfo, 'storage-workflow-access-en-light-desktop')

  await pick(page, page.getByRole('combobox', { name: 'Workflow' }), workflowTwoName)
  await page.getByRole('button', { name: 'Grant read access' }).click()
  await expect(page.locator('.rounded-md').filter({ hasText: workflowTwoName })).toBeVisible()

  const mobileContext = await browser.newContext({
    baseURL: testInfo.project.use.baseURL,
    viewport: { width: 390, height: 844 },
    deviceScaleFactor: 2,
  })
  try {
    const mobile = await mobileContext.newPage()
    await mobile.addInitScript(() => {
      localStorage.setItem('lang', 'vi')
      localStorage.setItem('theme', 'dark')
    })
    await mobile.goto('/login')
    await signIn(mobile, 'admin@example.com', 'admin123')
    await mobile.goto(`/storage/${cid}?tab=access&workflow=${wid}`)
    await expect(mobile.getByRole('tab', { name: vi.storage.accessTab })).toHaveAttribute('aria-selected', 'true')
    await expect(mobile.locator('.rounded-md').filter({ hasText: workflowName })).toBeVisible()
    expect(await mobile.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
    await capture(mobile, testInfo, 'storage-workflow-access-vi-dark-mobile')
  } finally {
    await mobileContext.close()
  }

  // Workflow 1 picks quarterly-report.csv directly and runs.
  await page.goto(`/workflows/${wid}`)
  await page.locator('.react-flow__node[data-id="llm"]').click()
  await page.locator('#config-tab-settings').click()
  await expect(page.getByText('This workflow does not have read access')).toHaveCount(0)

  await page.locator('#llm-storage-search').fill('quarterly')
  await pick(page, page.locator('#llm-storage-file'), filename)
  await page.locator('#save-btn').click()
  await expect(page.locator('#unsaved-badge')).toHaveCount(0)

  await page.locator('#run-tab').click()
  await page.locator('#run-input').fill('{"message": "summarize file"}')
  await page.locator('#run-btn').click()
  await expect(page.locator('#trace-summary')).toHaveAttribute('data-status', 'ok', { timeout: 30_000 })
  await page.locator('#llm-storage').scrollIntoViewIfNeeded()
  await capture(page, testInfo, 'storage-workflow-picker-run-en-light-desktop')
  const firstRun = (await (await page.request.get(`/api/workflows/${wid}/runs`, { headers })).json()).data[0]
  expect(firstRun.final_state.answer).toContain(`Attachments: document ${filename}`)

  // Workflow 2 reuses the exact same CSV file via state field doc_id.
  await page.goto(`/workflows/${wid2}`)
  await page.locator('.react-flow__node[data-id="llm"]').click()
  await page.locator('#config-tab-settings').click()
  await page.locator('#llm-storage-enabled').click()
  await pick(page, page.locator('#llm-storage-collection'), collectionName)
  await pick(page, page.locator('#llm-storage-source'), 'File ID from state field')
  await pick(page, page.locator('#llm-storage-field'), 'doc_id')
  await page.locator('#save-btn').click()
  await expect(page.locator('#unsaved-badge')).toHaveCount(0)

  await page.locator('#run-tab').click()
  await page.locator('#run-input').fill(JSON.stringify({ message: 'read from input', doc_id: fileId }))
  await page.locator('#run-btn').click()
  await expect(page.locator('#trace-summary')).toHaveAttribute('data-status', 'ok', { timeout: 30_000 })
  await page.locator('#llm-storage').scrollIntoViewIfNeeded()
  await capture(page, testInfo, 'storage-workflow-input-en-light-desktop')
  const secondRun = (await (await page.request.get(`/api/workflows/${wid2}/runs`, { headers })).json()).data[0]
  expect(secondRun.final_state.answer).toContain(`Attachments: document ${filename}`)

  // Revoke Workflow 1 only; verify Workflow 1 fails cleanly while Workflow 2 keeps running.
  await page.goto(`/storage/${cid}?tab=access`)
  await page.getByRole('button', { name: `Revoke access for ${workflowName}` }).click()
  const confirm = page.getByRole('alertdialog', { name: 'Revoke workflow access' })
  const submit = confirm.locator('[id$="-submit"]')
  await expect(submit).toBeDisabled()
  await confirm.getByRole('textbox').fill(workflowName)
  await submit.click()
  await expect(page.locator('.rounded-md').filter({ hasText: workflowName })).toHaveCount(0)
  await expect(page.locator('.rounded-md').filter({ hasText: workflowTwoName })).toBeVisible()

  await page.goto(`/workflows/${wid}`)
  await page.locator('#run-tab').click()
  await page.locator('#run-input').fill('{"message": "after revoke"}')
  await page.locator('#run-btn').click()
  await expect(page.locator('#trace-summary')).toHaveAttribute('data-status', 'error', { timeout: 30_000 })
  await expect(page.locator('#trace-timeline')).toContainText('The workflow does not have access to this Storage collection')

  await page.goto(`/workflows/${wid2}`)
  await page.locator('#run-tab').click()
  await page.locator('#run-input').fill(JSON.stringify({ message: 'still authorized', doc_id: fileId }))
  await page.locator('#run-btn').click()
  await expect(page.locator('#trace-summary')).toHaveAttribute('data-status', 'ok', { timeout: 30_000 })

  // Deleting the file leaves Workflow 1 showing recoverable unavailable hints in EN and VI.
  expect((await page.request.delete(`/api/storage/collections/${cid}/files/${fileId}`, { headers })).ok()).toBeTruthy()
  await page.goto(`/workflows/${wid}`)
  await page.locator('.react-flow__node[data-id="llm"]').click()
  await page.locator('#config-tab-settings').click()
  await expect(page.getByText('This workflow does not have read access to the selected collection yet.')).toBeVisible()
  await expect(page.getByText('The saved file is missing or unavailable. Pick another file or turn this off.')).toBeVisible()

  const viContext = await browser.newContext({
    baseURL: testInfo.project.use.baseURL,
    viewport: { width: 1440, height: 900 },
    deviceScaleFactor: 2,
  })
  try {
    const viPage = await viContext.newPage()
    await viPage.addInitScript(() => {
      localStorage.setItem('lang', 'vi')
      localStorage.setItem('theme', 'dark')
    })
    await viPage.goto('/login')
    await signIn(viPage, 'admin@example.com', 'admin123')
    await viPage.goto(`/workflows/${wid}`)
    await viPage.locator('.react-flow__node[data-id="llm"]').click()
    await viPage.locator('#config-tab-settings').click()
    await expect(viPage.getByText(vi.storage.grantMissing)).toBeVisible()
    await expect(viPage.getByText(vi.storage.unavailableFileHint)).toBeVisible()
    await viPage.locator('#llm-storage').scrollIntoViewIfNeeded()
    await capture(viPage, testInfo, 'storage-workflow-unavailable-vi-dark-desktop')
  } finally {
    await viContext.close()
  }
})

test('grants read_write access, runs a Storage write_file node, and lists the created file', async ({ page }) => {
  await page.addInitScript(() => {
    localStorage.setItem('lang', 'en')
    localStorage.setItem('theme', 'light')
  })
  await page.goto('/login')
  const headers = { Authorization: `Bearer ${await signIn(page, 'admin@example.com', 'admin123')}` }

  const collectionName = `Writer docs ${Date.now().toString(36)}`
  const created = await page.request.post('/api/storage/collections', {
    headers,
    data: { name: collectionName },
  })
  expect(created.ok()).toBeTruthy()
  const cid = (await created.json()).data.id as string

  const wid = await newWorkflow(page, headers, {
    name: `Storage writer ${Date.now().toString(36)}`,
    state: [
      { name: 'message', type: 'string' },
      { name: 'result', type: 'object' },
    ],
    nodes: [
      N('s', 'start', 40),
      N('st', 'storage', 300, {
        label: 'Write file',
        collection_id: '',
        operation: 'write_file',
        filename: '',
        content: '',
        output_field: 'result',
      }),
      N('e', 'end', 560),
    ],
    edges: [
      { id: 'e1', source: 's', target: 'st' },
      { id: 'e2', source: 'st', target: 'e' },
    ],
  })

  await page.goto(`/storage/${cid}?tab=access&workflow=${wid}`)
  const grantSection = page.getByRole('region', { name: 'Workflow grants' })
  await pick(page, grantSection.getByRole('combobox', { name: 'Permission' }), 'Read & write')
  await grantSection.getByRole('button', { name: 'Grant read & write access' }).click()
  await expect(grantSection.locator('.rounded-md').filter({ hasText: 'Read & write' })).toBeVisible()

  await page.goto(`/workflows/${wid}`)
  await page.locator('.react-flow__node[data-id="st"]').click()
  await page.locator('#config-tab-settings').click()
  await pick(page, page.locator('#storage-node-collection'), collectionName)
  await expect(page.locator('#storage-node-operation')).toContainText('Write file')

  await page.locator('#storage-node-filename').click()
  await page.keyboard.type('summary.md')
  await page.locator('#storage-node-content').click()
  await page.keyboard.type('# Summary: ')
  await page.locator('#storage-node-content-insert').click()
  await page.getByRole('menuitem', { name: /message/ }).click()

  await page.locator('#save-btn').click()
  await expect(page.locator('#unsaved-badge')).toHaveCount(0)

  await page.locator('#run-tab').click()
  await page.locator('#run-input').fill('{"message": "Hello from Storage node"}')
  await page.locator('#run-btn').click()
  await expect(page.locator('#trace-summary')).toHaveAttribute('data-status', 'ok', { timeout: 30_000 })

  const filesRes = await page.request.get(`/api/storage/collections/${cid}/files`, { headers })
  expect(filesRes.ok()).toBeTruthy()
  const files = (await filesRes.json()).data.items as { id: string; name: string }[]
  expect(files.map(item => item.name)).toContain('summary.md')

  await page.goto(`/storage/${cid}`)
  await expect(page.getByRole('row').filter({ hasText: 'summary.md' })).toBeVisible()
})
