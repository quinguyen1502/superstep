import { readFile } from 'node:fs/promises'
import { expect, test } from '@playwright/test'
import { signIn } from './helpers'

test('manages Storage public share links, anonymous collection and single-file views, rotation, and revocation', async ({ page, browser }) => {
  const collectionName = `Share Box ${Date.now().toString(36)}`
  const notesBody = 'Hello from Storage Share\n'
  const reportBody = 'name,score\nAlice,99\n'

  await page.addInitScript(() => localStorage.setItem('lang', 'en'))
  await page.goto('/login')
  await signIn(page, 'admin@example.com', 'admin123')
  await page.goto('/storage')

  await page.getByRole('button', { name: 'Create collection' }).first().click()
  const createDialog = page.getByRole('dialog')
  await createDialog.getByLabel('Collection name').fill(collectionName)
  await createDialog.getByLabel('Collection name').press('Enter')
  await expect(page.getByRole('heading', { name: collectionName })).toBeVisible()

  for (const [name, mimeType, contents] of [
    ['notes.txt', 'text/plain', notesBody],
    ['report.csv', 'text/csv', reportBody],
  ] as const) {
    await page.getByRole('button', { name: 'Upload file' }).first().click()
    const uploadDialog = page.getByRole('dialog', { name: 'Upload file' })
    const chooser = page.waitForEvent('filechooser')
    await uploadDialog.getByLabel('Upload file').click()
    await (await chooser).setFiles({ name, mimeType, buffer: Buffer.from(contents) })
    await expect(uploadDialog).toHaveCount(0)
    await expect(page.getByRole('row').filter({ hasText: name })).toBeVisible()
  }

  // Create collection share link from Share links tab
  await page.getByRole('tab', { name: 'Share links' }).click()
  await page.getByRole('button', { name: 'Create share link' }).click()
  let dialog = page.getByRole('dialog')
  await dialog.getByLabel('Link name').fill('Public Docs')
  await dialog.getByRole('button', { name: 'Create share link' }).click()
  const collectionUrl = await dialog.getByRole('textbox', { name: 'Public link' }).inputValue()
  expect(collectionUrl).toContain('/storage-view#stsh_')
  await dialog.getByRole('button', { name: 'Close' }).first().click()
  await expect(dialog).toHaveCount(0)

  // Anonymous mobile visitor checks collection view, search, preview, and download
  const anonContext = await browser.newContext({
    viewport: { width: 390, height: 844 },
    acceptDownloads: true,
  })
  const anonPage = await anonContext.newPage()
  await anonPage.addInitScript(() => localStorage.setItem('lang', 'en'))
  await anonPage.goto(collectionUrl)
  await expect(anonPage.getByText('Read-only storage')).toBeVisible()
  await expect(anonPage.getByRole('heading', { name: 'Public Docs' })).toBeVisible()
  await expect(anonPage.getByRole('button', { name: 'notes.txt', exact: true })).toBeVisible()
  await expect(anonPage.getByRole('button', { name: 'report.csv', exact: true })).toBeVisible()
  const overflow = await anonPage.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(overflow).toBeLessThanOrEqual(0)

  await anonPage.getByLabel('Search files').fill('report')
  await expect(anonPage.getByRole('button', { name: 'report.csv', exact: true })).toBeVisible()
  await expect(anonPage.getByRole('button', { name: 'notes.txt', exact: true })).toHaveCount(0)
  await anonPage.getByLabel('Search files').fill('')
  await expect(anonPage.getByRole('button', { name: 'notes.txt', exact: true })).toBeVisible()

  await anonPage.getByRole('button', { name: 'Preview report.csv' }).click()
  const previewDialog = anonPage.getByRole('dialog')
  await expect(previewDialog.getByRole('cell', { name: 'Alice' })).toBeVisible()
  await previewDialog.getByRole('button', { name: 'Close' }).first().click()

  const dlPromise = anonPage.waitForEvent('download')
  await anonPage.getByRole('button', { name: 'Download notes.txt' }).click()
  const dl = await dlPromise
  const dlPath = await dl.path()
  expect(dlPath).toBeTruthy()
  expect(await readFile(dlPath!, 'utf8')).toBe(notesBody)

  // Quick single-file share from Files tab
  await page.getByRole('tab', { name: 'Files' }).click()
  await page.getByRole('button', { name: 'Share notes.txt' }).click()
  dialog = page.getByRole('dialog')
  await dialog.getByLabel('Link name').fill('Only Notes')
  await dialog.getByRole('button', { name: 'Create share link' }).click()
  const singleFileUrl = await dialog.getByRole('textbox', { name: 'Public link' }).inputValue()
  await dialog.getByRole('button', { name: 'Close' }).first().click()

  await anonPage.goto(singleFileUrl)
  await expect(anonPage.getByRole('heading', { name: 'Only Notes' })).toBeVisible()
  await expect(anonPage.getByText('notes.txt')).toBeVisible()
  const singleDlPromise = anonPage.waitForEvent('download')
  await anonPage.getByRole('button', { name: 'Download' }).click()
  const singleDl = await singleDlPromise
  const singleDlPath = await singleDl.path()
  expect(await readFile(singleDlPath!, 'utf8')).toBe(notesBody)

  // Rotate collection link and verify old token is immediately rejected
  await page.getByRole('tab', { name: 'Share links' }).click()
  await expect(page.getByText('Public Docs')).toBeVisible()
  await page.getByRole('button', { name: 'Rotate link for Public Docs' }).click()
  dialog = page.getByRole('dialog')
  await dialog.getByRole('button', { name: 'Rotate link' }).click()
  const rotatedUrl = await dialog.getByRole('textbox', { name: 'Public link' }).inputValue()
  expect(rotatedUrl).not.toBe(collectionUrl)
  await dialog.getByRole('button', { name: 'Close' }).first().click()

  await anonPage.goto(collectionUrl)
  await expect(anonPage.getByText('Link unavailable')).toBeVisible()
  await anonPage.goto(rotatedUrl)
  await expect(anonPage.getByRole('heading', { name: 'Public Docs' })).toBeVisible()

  // Revoke using exact share name confirmation
  await page.getByRole('button', { name: 'Revoke link for Public Docs' }).click()
  const confirmDialog = page.getByRole('alertdialog')
  await confirmDialog.getByRole('textbox').fill('Public Docs')
  await confirmDialog.getByRole('button', { name: 'Revoke link' }).click()
  await expect(confirmDialog).toHaveCount(0)

  await anonPage.reload()
  await expect(anonPage.getByText('Link unavailable')).toBeVisible()
  await anonContext.close()
})
