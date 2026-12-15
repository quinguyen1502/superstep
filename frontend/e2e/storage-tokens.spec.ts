import { expect, test } from '@playwright/test'
import { signIn } from './helpers'

test('issues, uses, rotates, and confirms revocation of a scoped Storage API token', async ({ page, request }) => {
  const collectionName = `Token Box ${Date.now().toString(36)}`
  await page.addInitScript(() => localStorage.setItem('lang', 'en'))
  await page.goto('/login')
  await signIn(page, 'admin@example.com', 'admin123')
  await page.goto('/storage')

  await page.getByRole('button', { name: 'Create collection' }).first().click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Collection name').fill(collectionName)
  await dialog.getByLabel('Collection name').press('Enter')
  await expect(page.getByRole('heading', { name: collectionName })).toBeVisible()
  const collectionId = page.url().split('/').at(-1)!

  await page.getByRole('tab', { name: 'Workflow access' }).click()
  const tokenSection = page.getByRole('region', { name: 'Storage API tokens' })
  await tokenSection.getByLabel('Token name').fill('CI Token')
  await tokenSection.getByRole('combobox', { name: 'Permission' }).click()
  await page.getByRole('option', { name: 'Read & write' }).click()
  await tokenSection.getByLabel('Allow file deletion').check()
  await tokenSection.getByRole('button', { name: 'Create token' }).click()

  const firstSecret = await tokenSection.getByLabel('New Storage API token').inputValue()
  expect(firstSecret).toMatch(/^sttok_/)

  // Exercise public v1 Storage API end-to-end with the scoped token
  const v1Files = `/api/v1/storage/collections/${collectionId}/files`
  const up = await request.post(v1Files, {
    headers: {
      Authorization: `Bearer ${firstSecret}`,
      'X-File-Name': encodeURIComponent('api.md'),
      'Content-Type': 'text/markdown',
    },
    data: '# API Upload\nHello\n',
  })
  expect(up.status()).toBe(201)
  const fileId = (await up.json()).data.id

  const list = await request.get(v1Files, { headers: { Authorization: `Bearer ${firstSecret}` } })
  expect(list.status()).toBe(200)
  expect((await list.json()).data.items.map((item: { id: string }) => item.id)).toContain(fileId)

  const dl = await request.get(`${v1Files}/${fileId}/download`, { headers: { Authorization: `Bearer ${firstSecret}` } })
  expect(dl.status()).toBe(200)
  expect(await dl.text()).toBe('# API Upload\nHello\n')

  const del = await request.delete(`${v1Files}/${fileId}`, { headers: { Authorization: `Bearer ${firstSecret}` } })
  expect(del.status()).toBe(200)

  // Rotate token -> old secret stops working, new secret succeeds
  const secretInput = tokenSection.getByLabel('New Storage API token')
  await tokenSection.getByRole('button', { name: 'Rotate token CI Token' }).click()
  await expect(secretInput).not.toHaveValue(firstSecret)
  const rotatedSecret = await secretInput.inputValue()
  expect(rotatedSecret).toMatch(/^sttok_/)

  expect((await request.get(v1Files, { headers: { Authorization: `Bearer ${firstSecret}` } })).status()).toBe(401)
  expect((await request.get(v1Files, { headers: { Authorization: `Bearer ${rotatedSecret}` } })).status()).toBe(200)

  // Revoke via exact name confirmation
  await tokenSection.getByRole('button', { name: 'Revoke token CI Token' }).click()
  const confirm = page.getByRole('alertdialog')
  await confirm.getByRole('textbox').fill('CI Token')
  await confirm.getByRole('button', { name: 'Revoke token' }).click()
  await expect(confirm).toHaveCount(0)
  await expect(tokenSection.getByText('No API tokens yet.')).toBeVisible()
  expect((await request.get(v1Files, { headers: { Authorization: `Bearer ${rotatedSecret}` } })).status()).toBe(401)
})
