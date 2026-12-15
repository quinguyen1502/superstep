import { expect, test } from '@playwright/test'
import { signIn } from './helpers'
import { expectRowAligned } from './helpers/alignment'
import vi from '../src/locales/vi.json' with { type: 'json' }

const collections = '/api/storage/collections'
const contents = 'name,priority\nFixture,high\n'

test('creates a collection, recovers an upload, previews and switches layout, downloads and confirms deletion', async ({ page }, testInfo) => {
  await page.addInitScript(() => localStorage.setItem('lang', 'en'))
  await page.goto('/login')
  await signIn(page, 'admin@example.com', 'admin123')
  await page.goto('/workflows')
  await page.getByRole('navigation', { name: 'Studio navigation' }).getByRole('link', { name: 'Storage' }).click()
  const nav = page.getByRole('navigation', { name: 'Studio navigation' })
  await expect(nav.getByRole('link', { name: 'Storage' })).toHaveAttribute('aria-current', 'page')
  await expectRowAligned(await nav.getByRole('link').all(), { label: 'Storage navigation' })
  const name = `Personal files ${Date.now().toString(36)}`
  await page.getByRole('button', { name: 'Create collection' }).first().click()
  const create = page.getByRole('dialog')
  await create.getByLabel('Collection name').fill(name)
  await create.getByLabel('Collection name').press('Enter')
  await expect(page.getByRole('heading', { name })).toBeVisible()
  await expect(page.getByText('No files yet')).toBeVisible()
  const fileList = `${collections}/${page.url().split('/').at(-1)}/files`
  const filename = 'Caf\u00e9 & QA.csv'
  const keys: string[] = []
  let allowFailure!: () => void
  const failure = new Promise<void>(resolve => { allowFailure = resolve })
  await page.route(`**${fileList}`, async route => {
    if (route.request().method() !== 'POST') { await route.continue(); return }
    keys.push(route.request().headers()['idempotency-key'])
    expect(route.request().headers()['x-file-name']).toBe(encodeURIComponent(filename))
    expect(route.request().headers()['x-requested-with']).toBe('studio')
    if (keys.length === 1) {
      await failure
      await route.fulfill({ status: 503, json: { success: false, error: { code: 'STORAGE_BACKEND_UNAVAILABLE' } } })
    } else await route.continue()
  })

  await page.getByRole('button', { name: 'Upload file' }).first().click()
  const uploadDialog = page.getByRole('dialog', { name: 'Upload file' })
  const picker = uploadDialog.getByLabel('Upload file')
  await picker.focus()
  await expect(picker).toBeFocused()
  const chooser = page.waitForEvent('filechooser')
  await picker.press('Enter')
  await (await chooser).setFiles({ name: filename, mimeType: 'text/csv', buffer: Buffer.from(contents) })
  try {
    await expect(uploadDialog.getByRole('status').filter({ hasText: /Uploading|Preparing/ })).toBeVisible()
    await expect(page.getByRole('table')).toHaveCount(0)
    await expect(picker).toBeDisabled()
    await expect(picker).toHaveCSS('opacity', '0')
    const path = testInfo.outputPath('storage-upload-en-light-desktop.png')
    await page.screenshot({ path, animations: 'disabled' })
    await testInfo.attach('storage-upload-en-light-desktop', { path, contentType: 'image/png' })
  } finally {
    allowFailure()
  }
  await expect(uploadDialog.getByRole('alert')).toContainText('File storage is temporarily unavailable')
  await uploadDialog.getByRole('button', { name: 'Retry' }).press('Enter')
  await expect(uploadDialog).toHaveCount(0)
  await expect(page.getByRole('row').filter({ hasText: filename })).toBeVisible()
  expect(keys).toHaveLength(2)
  expect(keys[0]).toBeTruthy()
  expect(keys[0]).toBe(keys[1])
  await expect(page.getByText('1 / 1000 files')).toBeVisible()

  await page.getByRole('button', { name: 'Collection actions' }).click()
  await expect(page.getByRole('menuitem', { name: 'Delete collection' })).toBeDisabled()
  await expect(page.getByText('Remove all files before deleting this collection.')).toBeVisible()
  await page.keyboard.press('Escape')

  await page.getByRole('button', { name: 'Grid' }).click()
  await expect(page.getByRole('table')).toHaveCount(0)
  await expect(page.getByRole('button', { name: filename, exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'List' }).click()
  await expect(page.getByRole('row').filter({ hasText: filename })).toBeVisible()

  await page.getByRole('button', { name: `Preview ${filename}` }).click()
  const preview = page.getByRole('dialog', { name: filename })
  await expect(preview.getByRole('cell', { name: 'Fixture' })).toBeVisible()
  await preview.getByRole('button', { name: 'Raw' }).click()
  await expect(preview.locator('pre')).toContainText('name,priority')
  await preview.getByRole('button', { name: 'Close' }).first().click()
  await expect(preview).toHaveCount(0)

  const search = page.getByRole('searchbox')
  await search.fill('missing')
  await expect(page.getByText('No matching files')).toBeVisible()
  await search.fill('CAF\u00c9')
  const getDownload = page.waitForEvent('download')
  await page.getByRole('button', { name: `Download ${filename}` }).press('Enter')
  const download = await getDownload
  expect(download.suggestedFilename()).toBe(filename)
  const stream = await download.createReadStream()
  const data: Buffer[] = []
  for await (const chunk of stream) data.push(chunk)
  expect(Buffer.concat(data).toString()).toBe(contents)

  await search.clear()
  await page.getByRole('button', { name: `Delete ${filename}` }).click()
  const fileDialog = page.getByRole('alertdialog', { name: 'Delete file' })
  const confirmFile = fileDialog.getByRole('button', { name: 'Delete', exact: true })
  await fileDialog.getByRole('textbox').fill(filename.toUpperCase())
  await expect(confirmFile).toBeDisabled()
  await fileDialog.getByRole('textbox').fill(filename)
  await confirmFile.press('Enter')
  await expect(page.getByText('No files yet')).toBeVisible()

  await page.getByRole('button', { name: 'Collection actions' }).click()
  await page.getByRole('menuitem', { name: 'Delete collection' }).click()
  const collectionDialog = page.getByRole('alertdialog', { name: 'Delete collection' })
  const confirmCollection = collectionDialog.getByRole('button', { name: 'Delete', exact: true })
  await expect(confirmCollection).toBeDisabled()
  await collectionDialog.getByRole('textbox').fill(name)
  await confirmCollection.click()
  await expect(page).toHaveURL(/\/storage$/)
  await expect(page.getByRole('link', { name })).toHaveCount(0)
})

test('drops a file in a team collection and removes stale metadata after membership is revoked', async ({ page, browser }, testInfo) => {
  await page.addInitScript(() => localStorage.setItem('lang', 'en'))
  await page.goto('/login')
  const email = `storage-viewer-${Date.now().toString(36)}@example.test`
  const registration = await page.request.post('/api/auth/register', { data: { email, password: 'secret12' } })
  expect(registration.ok()).toBeTruthy()
  const viewerLogin = await page.request.post('/api/auth/login', { data: { email, password: 'secret12' } })
  const viewerId = (await viewerLogin.json()).data.user.id
  const headers = { Authorization: `Bearer ${await signIn(page, 'admin@example.com', 'admin123')}` }
  const team = `Storage team ${Date.now().toString(36)}`
  const response = await page.request.post('/api/teams', { headers, data: { name: team } })
  expect(response.ok()).toBeTruthy()
  const teamId = (await response.json()).data.id
  for (const member of ['admin@example.com', email]) {
    expect((await page.request.post(`/api/teams/${teamId}/members`, { headers, data: { email: member } })).ok()).toBeTruthy()
  }
  expect((await page.request.patch(`/api/admin/users/${viewerId}`, { headers, data: { role: 'viewer' } })).ok()).toBeTruthy()

  await page.goto('/storage')
  const name = 'Team recordings'
  await page.getByRole('button', { name: 'Create collection' }).first().click()
  const create = page.getByRole('dialog')
  await create.getByLabel('Collection name').fill(name)
  await create.getByRole('combobox', { name: 'Ownership' }).click()
  await page.getByRole('option', { name: team }).click()
  await create.getByRole('button', { name: 'Create collection' }).click()
  await expect(page.getByRole('heading', { name })).toBeVisible()

  await page.getByRole('button', { name: 'Upload file' }).first().click()
  const uploadDialog = page.getByRole('dialog', { name: 'Upload file' })
  const filename = 'meeting notes.csv'
  const transfer = await page.evaluateHandle(([data, name]) => {
    const transfer = new DataTransfer()
    transfer.items.add(new File([data], name, { type: 'text/csv' }))
    return transfer
  }, [contents, filename])
  await uploadDialog.getByText('Drop a file here or browse').dispatchEvent('drop', { dataTransfer: transfer })
  await expect(uploadDialog).toHaveCount(0)
  await expect(page.getByRole('row').filter({ hasText: filename })).toBeVisible()

  const viewerContext = await browser.newContext({ baseURL: testInfo.project.use.baseURL, viewport: { width: 390, height: 844 } })
  try {
    const viewer = await viewerContext.newPage()
    await viewer.addInitScript(() => {
      localStorage.setItem('lang', 'vi')
      localStorage.setItem('theme', 'dark')
    })
    await viewer.goto('/login')
    await signIn(viewer, email, 'secret12')
    const collectionUrl = page.url()
    const storageListUrl = new URL('/storage', collectionUrl).toString()
    await viewer.goto(storageListUrl)
    const nav = viewer.getByRole('navigation', { name: vi.dataset.navigation })
    await expect(nav.getByRole('link', { name: vi.storage.title })).toBeVisible()
    const headerBounds = (await viewer.getByRole('banner').boundingBox())!
    const logoBounds = (await viewer.getByRole('link', { name: 'Superstep' }).boundingBox())!
    const navBounds = (await nav.boundingBox())!
    expect(logoBounds.y - headerBounds.y).toBeGreaterThanOrEqual(8)
    expect(headerBounds.y + headerBounds.height - navBounds.y - navBounds.height).toBeGreaterThanOrEqual(8)
    const collectionLink = viewer.getByRole('link', { name })
    await expect(collectionLink).toBeVisible()
    expect(await viewer.evaluate(() => document.documentElement.scrollWidth)).toBe(390)

    await collectionLink.click()
    await expect(viewer).toHaveURL(collectionUrl)
    await expect(viewer.getByRole('banner')).toHaveCount(0)
    await expect(viewer.getByRole('navigation', { name: vi.dataset.navigation })).toHaveCount(0)
    const mobileHeader = viewer.getByTestId('storage-mobile-header')
    await expect(mobileHeader).toBeVisible()
    expect(Math.round((await mobileHeader.boundingBox())!.y)).toBe(0)
    const backBtn = mobileHeader.locator('#storage-back-btn')
    await expect(backBtn).toBeVisible()
    await expect(mobileHeader.getByRole('heading', { name })).toBeVisible()
    await expect(viewer.getByText(vi.storage.readOnly)).toBeVisible()
    await expectRowAligned([
      viewer.getByRole('searchbox'),
      viewer.getByRole('button', { name: vi.storage.listView, exact: true }),
      viewer.getByRole('button', { name: vi.storage.gridView, exact: true }),
    ], { label: 'mobile storage search and layout toolbar' })
    await expect(viewer.getByRole('button', { name: vi.storage.previewNamed.replace('{{name}}', filename) })).toBeEnabled()
    await expect(viewer.getByRole('button', { name: vi.storage.downloadNamed.replace('{{name}}', filename) })).toBeEnabled()
    await expect(viewer.getByRole('button', { name: vi.storage.createCollection })).toHaveCount(0)
    await expect(viewer.getByRole('button', { name: vi.storage.deleteNamed.replace('{{name}}', filename) })).toHaveCount(0)
    await expect(viewer.getByRole('button', { name: vi.storage.uploadFile })).toHaveCount(0)
    expect(await viewer.evaluate(() => document.documentElement.scrollWidth)).toBe(390)
    const path = testInfo.outputPath('storage-reader-vi-dark-mobile.png')
    await viewer.screenshot({ path, animations: 'disabled' })
    await testInfo.attach('storage-reader-vi-dark-mobile', { path, contentType: 'image/png' })

    expect((await page.request.delete(`/api/teams/${teamId}/members/${viewerId}`, { headers })).ok()).toBeTruthy()
    await viewer.getByRole('searchbox').fill('meeting')
    await expect(viewer.getByRole('alert')).toContainText(vi.errors.STORAGE_COLLECTION_NOT_FOUND)
    await expect(viewer.getByTestId('storage-mobile-header')).toBeVisible()
    await expect(viewer.getByRole('heading', { name })).toHaveCount(0)
    await expect(viewer.getByRole('link', { name })).toHaveCount(0)
    await expect(viewer.getByText(filename)).toHaveCount(0)
    await backBtn.click()
    await expect(viewer).toHaveURL(/\/storage$/)
    await expect(viewer.getByRole('link', { name })).toHaveCount(0)
  } finally {
    await viewerContext.close()
  }
})

test('hides Storage navigation and explains an unavailable deep link when the feature is off', async ({ page }) => {
  await page.addInitScript(() => localStorage.setItem('lang', 'en'))
  await page.route('**/api/health', async route => {
    const response = await route.fetch()
    const body = await response.json()
    await route.fulfill({ response, json: { ...body, data: { ...body.data, storage_enabled: false } } })
  })
  await page.route('**/api/storage/collections?*', route => route.fulfill({
    status: 404,
    json: { success: false, error: { code: 'STORAGE_DISABLED' } },
  }))
  await page.goto('/login')
  await signIn(page, 'admin@example.com', 'admin123')
  await page.goto('/storage')
  await expect(page.getByRole('alert')).toContainText('Storage is turned off on this server')
  const nav = page.getByRole('navigation', { name: 'Studio navigation' })
  await expect(nav.getByRole('link', { name: 'Storage' })).toHaveCount(0)
  await nav.getByRole('link', { name: 'Workflows' }).click()
  await expect(nav.getByRole('link', { name: 'Storage' })).toHaveCount(0)
})
