import { mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { test, expect, type Page, type TestInfo } from '@playwright/test'
import { login, newWorkflow, signIn, SIMPLE } from './helpers'
import { expectRowAligned } from './helpers/alignment'
import { vt } from './catalog'
// phones (below 768px). The pages never scroll sideways; the editor shows one pane at a time with a tab bar
// at the bottom (Canvas · Nodes · Config · Run, plus Chat while it is open).
const PHONE = { width: 375, height: 812 }
const noSideScroll = async (page: Page) =>
  expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0)

test('Workflow list and Settings fit a phone', async ({ page }) => {
  await page.setViewportSize(PHONE)
  await login(page)
  await expect(page.locator('#wf-search')).toBeInViewport({ ratio: 1 })
  await expect(page.locator('#new-wf')).toBeInViewport({ ratio: 1 })
  await noSideScroll(page)
  await page.goto('/settings/profile')
  await expect(page.locator('#settings-profile')).toBeVisible()
  await noSideScroll(page)
  await page.locator('#settings-nav-teams').scrollIntoViewIfNeeded(); await page.locator('#settings-nav-teams').click()
  await expect(page).toHaveURL(/\/settings\/teams$/)
})

test('Editor on a phone: tab bar, tap to add a node, Config for the selection, Run and Chat panes', async ({ page }) => {
  await page.setViewportSize(PHONE)
  const H = await login(page); const wid = await newWorkflow(page, H, SIMPLE(`Phone ${Date.now()}`))
  await page.evaluate(() => localStorage.setItem('theme', 'dark'))
  await page.goto(`/workflows/${wid}`)
  await expect(page.locator('html')).toHaveClass(/dark/)
  const tab = (id: string) => page.locator(`#mobile-tab-${id}`)
  await expect(tab('canvas')).toHaveAttribute('data-state', 'active')
  for (const id of ['run-btn', 'save-btn', 'more-btn']) await expect(page.locator(`#${id}`)).toBeInViewport({ ratio: 1 })
  await expect(page.locator('#step-btn')).toBeHidden()
  await expect(page.locator('#config-panel')).toBeHidden()
  await noSideScroll(page)

  // a tap on a node marks the Config tab; Config shows that node
  await page.locator('.react-flow__node', { hasText: 'Reply' }).click()
  await expect(page.getByTestId('mobile-config-dot')).toBeVisible()
  await tab('config').click()
  await expect(page.locator('#config-panel')).toBeVisible()
  await page.locator('#config-tab-settings').click()
  await expect(page.locator('#llm-prompt')).toBeVisible()
  const checkActiveUnderline = (id: string) => expect.poll(() => page.locator(id).evaluate(el => {
    const style = getComputedStyle(el)
    return style.borderBottomWidth === '2px' && style.borderBottomColor === style.color
  })).toBe(true)
  await checkActiveUnderline('#config-tab-settings')
  const addField = page.locator('#config-pane-settings').getByRole('button', { name: vt('editor.newField.title'), exact: true })
  await expect(addField).toHaveAttribute('data-variant', 'ghost')
  await addField.scrollIntoViewIfNeeded()
  await page.screenshot({ path: test.info().outputPath('mobile-dark-prompt.png'), animations: 'disabled' })
  await addField.click()
  await expect(page.getByRole('dialog', { name: vt('editor.newField.title') })).toBeVisible()
  await page.keyboard.press('Escape')

  // Run switches to the Run pane: input above the logs
  await page.locator('#run-btn').click()
  await expect(tab('run')).toHaveAttribute('data-state', 'active')
  await expect(page.locator('#trace-summary')).toHaveAttribute('data-status', 'ok', { timeout: 20_000 })
  const input = await page.locator('#run-input').boundingBox(); const trace = await page.locator('#trace-summary').boundingBox()
  expect(trace!.y).toBeGreaterThan(input!.y + input!.height)

  // Nodes: a tap adds the node in the middle of the canvas, selected
  await tab('nodes').click()
  await expect(page.locator('#palette-tap-hint')).toBeVisible()
  await checkActiveUnderline('#palette-nodes-tab')
  await page.screenshot({ path: test.info().outputPath('mobile-dark-tabs.png'), animations: 'disabled' })
  // the first card's top border is not clipped by the scroll area
  const top = await page.locator('#palette-nodes').evaluate(el => el.querySelector('[data-testid=palette-card]')!.getBoundingClientRect().top - el.querySelector('[data-slot=scroll-area-viewport]')!.getBoundingClientRect().top)
  expect(top).toBeGreaterThan(0)
  await expect(page.getByTestId('palette-add')).toHaveCount(await page.getByTestId('palette-card').count())
  await page.locator('[data-testid=palette-card][data-type=human]').getByTestId('palette-add').click()
  await expect(tab('canvas')).toHaveAttribute('data-state', 'active')
  await expect(page.locator('.react-flow__node')).toHaveCount(4)
  await expect(page.locator('.react-flow__node.selected')).toHaveCount(1)
  await tab('config').click(); await expect(page.locator('#human-prompt')).toBeVisible()
  // Start and End cards add on a tap too (they used to look tappable and do nothing)
  await tab('nodes').click(); await page.locator('[data-testid=palette-card][data-type=end]').click()
  await expect(page.locator('.react-flow__node')).toHaveCount(5)

  // the Code tab's toolbar wraps instead of pushing the page sideways
  await tab('run').click(); await page.locator('#code-tab').click()
  await expect(page.locator('#code-download-project')).toBeInViewport({ ratio: 1 })
  await noSideScroll(page)

  // Version history stacks its list above the diff on a phone
  await tab('canvas').click(); await page.locator('#more-btn').click(); await page.locator('#versions-btn').click()
  await expect(page.locator('#version-diff')).toBeVisible()
  const dlg = (await page.getByRole('dialog').boundingBox())!; const diff = (await page.locator('#version-diff').boundingBox())!
  expect(diff.x + diff.width).toBeLessThanOrEqual(dlg.x + dlg.width)
  await page.keyboard.press('Escape')

  // Chat opens as its own pane and closes back to the canvas
  await page.locator('#chat-open').click()
  await expect(tab('chat')).toHaveAttribute('data-state', 'active')
  await page.locator('#chat-open').click()
  await expect(tab('chat')).toHaveCount(0)
  await expect(tab('canvas')).toHaveAttribute('data-state', 'active')
  await noSideScroll(page)
})

test('From 768px the editor keeps its side-by-side panels', async ({ page }) => {
  await page.setViewportSize({ width: 1024, height: 768 })
  const H = await login(page); const wid = await newWorkflow(page, H, SIMPLE(`Tablet ${Date.now()}`))
  await page.goto(`/workflows/${wid}`)
  await expect(page.locator('#run-input')).toBeVisible()
  await expect(page.locator('#mobile-editor')).toHaveCount(0)
  await expect(page.locator('#step-btn')).toBeVisible()
})

async function captureTheme(page: Page, info: TestInfo, name: string) {
  for (const theme of ['light', 'dark'] as const) {
    await page.evaluate(active => document.documentElement.classList.toggle('dark', active === 'dark'), theme)
    const filename = `${name}-${theme}.png`
    const path = info.outputPath(filename)
    await page.screenshot({ path, animations: 'disabled' })
    await info.attach(`${name}-${theme}`, { path, contentType: 'image/png' })
    const shotsDir = process.env.MOBILE_POLISH_SHOTS_DIR
    if (shotsDir) {
      mkdirSync(shotsDir, { recursive: true })
      await page.screenshot({ path: join(shotsDir, filename), animations: 'disabled' })
    }
  }
}

test('Sign-in demo button uses outline contrast in light and dark themes on mobile', async ({ page }, info) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.route('**/api/auth/options', route => route.fulfill({
    status: 200,
    contentType: 'application/json',
    body: JSON.stringify({ success: true, data: { demo: false, reset: 'email', demo_mode: { email: 'demo@example.com', password: 'demo-password' } } }),
  }))
  await page.goto('/login')
  const demoBtn = page.locator('#demo-try')
  await expect(demoBtn).toBeVisible()
  await expect(demoBtn).toHaveAttribute('data-variant', 'outline')
  const borderColor = await demoBtn.evaluate(el => getComputedStyle(el).borderTopColor)
  expect(borderColor).not.toBe('rgba(0, 0, 0, 0)')
  await noSideScroll(page)
  await captureTheme(page, info, 'mobile-auth-demo')
})

test('StudioHeader unifies utility controls, wrapping, and spacing across Studio pages on phones', async ({ page }, info) => {
  await page.goto('/login')
  await signIn(page, 'admin@example.com', 'admin123')
  for (const viewport of [{ width: 375, height: 812 }, { width: 390, height: 844 }]) {
    await page.setViewportSize(viewport)
    for (const [route, hasNav] of [['/workflows', true], ['/datasets', true], ['/storage', true], ['/approvals', false], ['/settings/profile', false]] as const) {
      await page.goto(route)
      const header = page.getByRole('banner')
      await expect(header).toBeVisible()
      await expect(header.locator('#pending-badge')).toBeVisible()
      await expect(header.locator('#notify-bell')).toBeVisible()
      const headerBounds = (await header.boundingBox())!
      const logoBounds = (await header.getByRole('link', { name: 'Superstep' }).boundingBox())!
      expect(logoBounds.y - headerBounds.y, `${route} top breathing room at ${viewport.width}px`).toBeGreaterThanOrEqual(8)
      if (hasNav) {
        const nav = header.getByRole('navigation', { name: vt('dataset.navigation') })
        await expect(nav).toBeVisible()
        const navBounds = (await nav.boundingBox())!
        expect(headerBounds.y + headerBounds.height - navBounds.y - navBounds.height, `${route} bottom breathing room at ${viewport.width}px`).toBeGreaterThanOrEqual(8)
      }
      await noSideScroll(page)
    }
  }
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/workflows')
  await expect(page.locator('#new-wf')).toBeVisible()
  await captureTheme(page, info, 'mobile-workflows-header')
})

test('Datasets on mobile splits catalog list and dedicated detail screen, and maximizes table viewport', async ({ page, browser }, info) => {
  await page.goto('/login')
  const viewerEmail = `dsmobviewer${Date.now().toString(36)}@example.com`
  expect((await page.request.post('/api/auth/register', { data: { email: viewerEmail, password: 'secret12' } })).ok()).toBeTruthy()
  const viewerId = (await (await page.request.post('/api/auth/login', { data: { email: viewerEmail, password: 'secret12' } })).json()).data.user.id
  const headers = { Authorization: `Bearer ${await signIn(page, 'admin@example.com', 'admin123')}` }
  const teamId = (await (await page.request.post('/api/teams', { headers, data: { name: `MobView ${Date.now().toString(36)}` } })).json()).data.id
  for (const email of ['admin@example.com', viewerEmail]) {
    expect((await page.request.post(`/api/teams/${teamId}/members`, { headers, data: { email } })).ok()).toBeTruthy()
  }
  expect((await page.request.patch(`/api/admin/users/${viewerId}`, { headers, data: { role: 'viewer' } })).ok()).toBeTruthy()

  const created = await page.request.post('/api/datasets', { headers, data: {
    name: 'Support tickets mobile',
    description: 'Sample tickets for trying filters, grouping, summaries, and paging.',
    team_id: teamId,
    columns: [
      { key: 'ticket_id', label: 'Ticket ID', kind: 'number', unique: true },
      { key: 'subject', label: 'Subject', kind: 'text' },
      { key: 'priority', label: 'Priority', kind: 'text' },
    ],
  } })
  expect(created.ok()).toBeTruthy()
  const dataset = (await created.json()).data
  const imported = await page.request.post('/api/datasets/csv/import', { headers, data: {
    text: 'Ticket ID,Subject,Priority\n' + Array.from({ length: 20 }, (_, i) => `${i + 1},Ticket ${i + 1},High`).join('\n'),
    dataset_id: dataset.id, schema_revision: dataset.revision, mapping: ['ticket_id', 'subject', 'priority'],
  } })
  expect(imported.ok()).toBeTruthy()

  const editorCtx = await browser.newContext({ baseURL: info.project.use.baseURL, viewport: { width: 390, height: 844 } })
  try {
    const editor = await editorCtx.newPage()
    await editor.goto('/login')
    await signIn(editor, 'admin@example.com', 'admin123')
    await editor.goto('/datasets')

    const listBanner = editor.getByRole('banner')
    await expect(listBanner).toBeVisible()
    await expect(listBanner.locator('#pending-badge')).toBeVisible()
    const datasetLink = editor.getByRole('link', { name: 'Support tickets mobile' })
    await expect(datasetLink).toBeVisible()
    await expect(editor.getByRole('button', { name: vt('dataset.expandCatalog') })).toHaveCount(0)
    await expect(editor.getByRole('button', { name: vt('dataset.collapseCatalog') })).toHaveCount(0)
    await expect(editor.getByText(vt('dataset.selectDataset'))).toHaveCount(0)
    await noSideScroll(editor)
    await captureTheme(editor, info, 'mobile-datasets-list')

    await datasetLink.click()
    await expect(editor).toHaveURL(new RegExp(`/datasets/${dataset.id}$`))
    await expect(editor.getByTestId('dataset-row')).toHaveCount(20)

    await expect(editor.locator('#pending-badge')).toHaveCount(0)
    await expect(editor.locator('#notify-bell')).toHaveCount(0)
    await expect(editor.getByRole('navigation', { name: vt('dataset.navigation') })).toHaveCount(0)
    await expect(editor.getByRole('complementary', { name: vt('dataset.catalog') })).toHaveCount(0)

    const mobileHeader = editor.getByTestId('dataset-mobile-header')
    await expect(mobileHeader).toBeVisible()
    expect(Math.round((await mobileHeader.boundingBox())!.y)).toBe(0)
    const backBtn = mobileHeader.locator('#dataset-back-btn')
    const actionsBtn = mobileHeader.getByRole('button', { name: vt('dataset.datasetActions') })
    await expect(mobileHeader.getByRole('heading', { name: 'Support tickets mobile' })).toBeVisible()
    await expectRowAligned([backBtn, actionsBtn], { label: 'dataset mobile detail header' })

    await expect(editor.getByRole('button', { name: vt('shortcuts.title') })).toBeHidden()
    await expect(editor.getByRole('button', { name: vt('dataset.filter'), exact: true })).toBeVisible()
    await expect(editor.getByRole('button', { name: vt('dataset.sort'), exact: true })).toBeVisible()
    await expect(editor.getByRole('button', { name: vt('dataset.visibleColumns') })).toBeVisible()
    await expect(editor.getByRole('searchbox', { name: vt('dataset.searchRows') })).toBeVisible()
    const layoutBtn = editor.getByRole('button', { name: vt('dataset.gridLayout') })
    await expect(layoutBtn).toBeVisible()

    const containerHeight = await editor.locator('[data-slot="table-container"]').evaluate(el => el.getBoundingClientRect().height)
    expect(containerHeight).toBeGreaterThanOrEqual(420)
    await noSideScroll(editor)
    await captureTheme(editor, info, 'mobile-datasets-editor')

    await layoutBtn.click()
    const popover = editor.getByRole('dialog', { name: vt('dataset.gridLayout') })
    await expect(popover.getByLabel(vt('dataset.groupBy'))).toBeVisible()
    await expect(popover.getByRole('button', { name: vt('dataset.summary') })).toBeVisible()
    await expect(popover.getByLabel(vt('dataset.rowHeight'))).toBeVisible()
    await expect(popover.getByLabel(vt('dataset.freezeColumns'))).toBeVisible()
    await editor.keyboard.press('Escape')

    await backBtn.click()
    await expect(editor).toHaveURL(/\/datasets$/)
    await expect(editor.getByRole('banner').locator('#pending-badge')).toBeVisible()
    await expect(editor.getByRole('link', { name: 'Support tickets mobile' })).toBeVisible()

    await editor.goto('/datasets/nonexistent-mobile-id')
    await expect(editor.getByTestId('dataset-mobile-header')).toBeVisible()
    await expect(editor.locator('#dataset-back-btn')).toBeVisible()
    await expect(editor.getByTestId('dataset-not-found')).toBeVisible()
  } finally {
    await editorCtx.close()
  }

  const viewerCtx = await browser.newContext({ baseURL: info.project.use.baseURL, viewport: { width: 390, height: 844 } })
  try {
    const viewer = await viewerCtx.newPage()
    await viewer.goto('/login')
    await signIn(viewer, viewerEmail, 'secret12')
    await viewer.evaluate(() => localStorage.setItem('lang', 'en'))

    await viewer.goto('/datasets')
    const listTitle = viewer.getByRole('heading', { name: 'Datasets', exact: true })
    const listAlert = viewer.locator('#dataset-view-only').locator('..')
    const listLink = viewer.getByRole('link', { name: 'Support tickets mobile' })
    const listGroup = listLink.locator('..').locator('..')
    await expect(listTitle).toBeVisible()
    await expect(listAlert).toBeVisible()
    await expect(listLink).toBeVisible()
    const titleBox = (await listTitle.boundingBox())!
    const alertBox = (await listAlert.boundingBox())!
    const groupBox = (await listGroup.boundingBox())!
    expect(Math.abs(titleBox.x - alertBox.x)).toBeLessThanOrEqual(1)
    expect(Math.abs(titleBox.x - groupBox.x)).toBeLessThanOrEqual(1)
    expect(alertBox.y - (titleBox.y + titleBox.height)).toBeGreaterThanOrEqual(8)
    expect(groupBox.y - (alertBox.y + alertBox.height)).toBeGreaterThanOrEqual(8)
    await noSideScroll(viewer)
    await captureTheme(viewer, info, 'mobile-polish-datasets-list')

    await viewer.evaluate(() => localStorage.setItem('lang', 'vi'))
    await viewer.goto(`/datasets/${dataset.id}`)
    await expect(viewer.getByTestId('dataset-row')).toHaveCount(20)
    await expect(viewer.locator('#pending-badge')).toHaveCount(0)
    await expect(viewer.getByTestId('dataset-mobile-header')).toBeVisible()
    await expect(viewer.locator('#dataset-view-only')).toHaveText(vt('dataset.viewOnlyReason'))
    const showBtn = viewer.getByRole('button', { name: vt('dataset.showNotice') })
    await expect(showBtn).toHaveAttribute('aria-expanded', 'false')
    const noticeRow = viewer.locator('#dataset-view-only').locator('..')
    await expectRowAligned([noticeRow.locator('svg').first(), viewer.locator('#dataset-view-only'), showBtn], { sameHeight: false, label: 'mobile view-only notice' })
    await noSideScroll(viewer)
    await captureTheme(viewer, info, 'mobile-datasets-viewer')
    await showBtn.click()
    await expect(viewer.getByRole('button', { name: vt('dataset.hideNotice') })).toHaveAttribute('aria-expanded', 'true')
  } finally {
    await viewerCtx.close()
  }
})

test('Mobile polish: Settings inline FilterBar, Profile alert icon alignment, Studio MCP copy button, and Storage 2-screen UX', async ({ page }, info) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.route('**/api/me', async route => {
    const response = await route.fetch()
    const body = await response.json()
    await route.fulfill({ response, json: { ...body, data: { ...body.data, read_only: true } } })
  })
  const headers = await login(page)
  const colName = `Operations docs ${Date.now().toString(36)}`
  const createdCol = await page.request.post('/api/storage/collections', { headers, data: { name: colName } })
  expect(createdCol.ok()).toBeTruthy()
  const cid = (await createdCol.json()).data.id as string
  for (const [fname, ctype, content] of [
    ['routing-rules.json', 'application/json', '{"tier":"priority"}\n'],
    ['release-checklist.txt', 'text/plain', '1. Verify mobile polish\n'],
  ] as const) {
    expect((await page.request.post(`/api/storage/collections/${cid}/files`, {
      headers: { ...headers, 'X-File-Name': encodeURIComponent(fname), 'Content-Type': ctype },
      data: Buffer.from(content),
    })).ok()).toBeTruthy()
  }
  await page.evaluate(() => localStorage.setItem('lang', 'en'))

  await page.goto('/settings/audit')
  await expect(page.locator('#audit-filters-action')).toBeVisible()
  await expectRowAligned([page.locator('#audit-filters-action'), page.locator('#audit-filters-kind')], { label: 'audit mobile filter selects' })
  await noSideScroll(page)
  await captureTheme(page, info, 'mobile-polish-audit')

  await page.goto('/settings/channels')
  await expect(page.locator('#channel-filters-status')).toBeVisible()
  await expectRowAligned([page.locator('#channel-filters-status'), page.locator('#channel-filters-scope')], { label: 'channels mobile filter selects' })
  await noSideScroll(page)
  await captureTheme(page, info, 'mobile-polish-channels')

  await page.goto('/settings/activity')
  await expect(page.locator('#activity-filters-category')).toBeVisible()
  await expectRowAligned([page.locator('#activity-filters-category'), page.locator('#activity-filters-since')], { label: 'activity mobile filter selects' })
  await noSideScroll(page)

  await page.goto('/settings/profile')
  const roAlert = page.locator('#password-read-only')
  await roAlert.scrollIntoViewIfNeeded()
  await expect(roAlert).toBeVisible()
  const iconBox = (await roAlert.locator('svg').first().boundingBox())!
  const textBox = (await roAlert.locator('[data-slot="alert-description"]').boundingBox())!
  expect(Math.abs((iconBox.y + iconBox.height / 2) - (textBox.y + textBox.height / 2))).toBeLessThanOrEqual(1.5)
  await noSideScroll(page)
  await captureTheme(page, info, 'mobile-polish-profile-alert')

  await page.goto('/settings/tokens')
  const mcpCard = page.locator('#studio-mcp-card')
  await mcpCard.scrollIntoViewIfNeeded()
  const snippetBox = (await page.locator('#studio-mcp-snippet').boundingBox())!
  const copyBtnBox = (await page.locator('#studio-mcp-copy-snippet').boundingBox())!
  const codeHeaderBox = (await mcpCard.locator('[data-slot="code-block-header"]').boundingBox())!
  expect(copyBtnBox.y).toBeGreaterThanOrEqual(codeHeaderBox.y + codeHeaderBox.height - 1)
  expect(copyBtnBox.y).toBeGreaterThanOrEqual(snippetBox.y - 1)
  expect(copyBtnBox.x + copyBtnBox.width).toBeLessThanOrEqual(snippetBox.x + snippetBox.width + 1)
  await expectRowAligned([page.locator('#studio-mcp-endpoint').locator('..'), page.locator('#studio-mcp-copy-url')], { label: 'studio mcp endpoint row' })
  await noSideScroll(page)
  await captureTheme(page, info, 'mobile-polish-studio-mcp')

  await page.goto('/storage')
  const colLink = page.getByRole('link', { name: colName })
  await expect(colLink).toBeVisible()
  await expect(page.getByRole('banner')).toBeVisible()
  await noSideScroll(page)
  await captureTheme(page, info, 'mobile-polish-storage-list')

  await colLink.click()
  await expect(page.getByTestId('storage-mobile-header')).toBeVisible()
  await expect(page.getByRole('banner')).toHaveCount(0)
  await expectRowAligned([
    page.getByRole('searchbox'),
    page.getByRole('button', { name: 'List', exact: true }),
    page.getByRole('button', { name: 'Grid', exact: true }),
  ], { label: 'storage mobile detail search and layout row' })
  await noSideScroll(page)
  await captureTheme(page, info, 'mobile-polish-storage-detail')
})
