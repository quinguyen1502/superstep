import { expect, test } from '@playwright/test'
import { N, newWorkflow, signIn } from './helpers'

test('grants Dataset and Storage workflow permissions inline in the Workflow Editor', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('lang', 'en'))
  await page.goto('/login')
  const headers = { Authorization: `Bearer ${await signIn(page, 'admin@example.com', 'admin123')}` }

  const dsRes = await page.request.post('/api/datasets', {
    headers,
    data: { name: `Inline DS ${Date.now().toString(36)}`, columns: [{ key: 'ticket', label: 'Ticket', kind: 'text' }] },
  })
  expect(dsRes.ok()).toBeTruthy()
  const dataset = (await dsRes.json()).data

  const stRes = await page.request.post('/api/storage/collections', {
    headers,
    data: { name: `Inline Box ${Date.now().toString(36)}` },
  })
  expect(stRes.ok()).toBeTruthy()
  const collection = (await stRes.json()).data

  const wid = await newWorkflow(page, headers, {
    name: `Inline grants ${Date.now().toString(36)}`,
    state: [{ name: 'result', type: 'object' }],
    nodes: [
      N('start', 'start', 40),
      N('ds', 'dataset', 260, {
        dataset_id: dataset.id,
        operation: 'find_rows',
        fields: [],
        arguments: {},
        output_field: 'result',
      }),
      N('st', 'storage', 480, {
        label: 'Storage step',
        collection_id: collection.id,
        operation: 'read_file',
        file_id: '',
        output_field: 'result',
      }),
      N('end', 'end', 700),
    ],
    edges: [
      { id: 'e1', source: 'start', target: 'ds' },
      { id: 'e2', source: 'ds', target: 'st' },
      { id: 'e3', source: 'st', target: 'end' },
    ],
  })

  await page.goto(`/workflows/${wid}`)

  // 1. Dataset node: read -> insert_row (upgrades to read_write) -> delete_row (adds allow_delete)
  await page.locator('.react-flow__node[data-id="ds"]').click()
  await page.locator('#config-tab-settings').click()
  await expect(page.getByText('Grant this workflow read access from the dataset’s Access menu.')).toBeVisible()
  await page.getByRole('button', { name: 'Grant read access' }).click()
  await expect(page.getByText('Grant this workflow read access from the dataset’s Access menu.')).toHaveCount(0)

  await page.getByRole('combobox', { name: 'Operation' }).click()
  await page.getByRole('option', { name: 'Insert row' }).click()
  await expect(page.getByText('Grant this workflow write access from the dataset’s Access menu.')).toBeVisible()
  await page.getByRole('button', { name: 'Grant read & write access' }).click()
  await expect(page.getByText('Grant this workflow write access from the dataset’s Access menu.')).toHaveCount(0)

  await page.getByRole('combobox', { name: 'Operation' }).click()
  await page.getByRole('option', { name: 'Delete row' }).click()
  await expect(page.getByText('Turn on Allow row deletion for this workflow in the dataset’s Access menu.')).toBeVisible()
  await page.getByRole('button', { name: 'Allow row deletion' }).click()
  await expect(page.getByText('Turn on Allow row deletion for this workflow in the dataset’s Access menu.')).toHaveCount(0)

  const dsGrant = await page.request.get(`/api/datasets/${dataset.id}/access/grants/${wid}`, { headers })
  expect(dsGrant.ok()).toBeTruthy()
  expect((await dsGrant.json()).data).toMatchObject({ permission: 'read_write', allow_delete: true })

  // 2. Storage node: read_file -> write_file (upgrades to read_write)
  await page.locator('.react-flow__node[data-id="st"]').click()
  await page.locator('#config-tab-settings').click()
  await expect(page.getByText('This workflow does not have read access to the selected collection yet.')).toBeVisible()
  await page.getByRole('button', { name: 'Grant read access' }).click()
  await expect(page.getByText('This workflow does not have read access to the selected collection yet.')).toHaveCount(0)

  await page.locator('#storage-node-operation').click()
  await page.getByRole('option', { name: 'Write file' }).click()
  await expect(page.getByText('This workflow does not have write access to the selected collection yet.')).toBeVisible()
  await page.getByRole('button', { name: 'Grant read & write access' }).click()
  await expect(page.getByText('This workflow does not have write access to the selected collection yet.')).toHaveCount(0)

  const stGrant = await page.request.get(`/api/storage/collections/${collection.id}/access/grants/${wid}`, { headers })
  expect(stGrant.ok()).toBeTruthy()
  expect((await stGrant.json()).data).toMatchObject({ granted: true, permission: 'read_write' })
})
