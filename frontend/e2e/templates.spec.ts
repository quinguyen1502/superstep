import { test, expect, type Page } from '@playwright/test'
import { readFileSync } from 'node:fs'
import { login, newWorkflow, N, signIn, SIMPLE } from './helpers'
import { confirmDelete } from './confirm'
import { vt } from './catalog'
// template gallery, save-as-template (sanitised), export → import → use → delete.

async function shot(page: Page, name: string) {
  const dir = process.env.TEMPLATE_SHOTS_DIR
  if (dir) await page.screenshot({ path: `${dir}/${name}.png`, animations: 'disabled' })
}

test('blank and built-in templates from the New workflow gallery', async ({ page }) => {
  await login(page)
  await page.locator('#new-wf').click(); const g = page.locator('#template-gallery'); await expect(g).toBeVisible()
  await expect(g.locator('[data-id=builtin-approval]')).toBeVisible()
  await expect(g.locator('[data-id=builtin-chatbot] [data-testid=tpl-preview] rect')).toHaveCount(3)
  await expect(g.locator('[data-id=builtin-chatbot] [data-testid=tpl-delete]')).toHaveCount(0)  // built-ins are read-only
  await g.locator('[data-id=builtin-router] button').first().click()
  await expect(page).toHaveURL(/\/workflows\/[^/]+$/); await expect(page.locator('.react-flow__node')).toHaveCount(7)
  await expect(page.locator('#validation-errors')).toHaveCount(0)  // nothing to pick: no list
  //: a template that needs a knowledge base says so when it opens, and on the node
  await page.goto('/workflows'); await page.locator('#new-wf').click(); await g.locator('[data-id=builtin-rag] button').first().click()
  await expect(page.locator('#validation-errors')).toContainText(vt('editor.errorsTitle_one', { count: '1' }))
  await expect(page.locator('#validation-errors')).toContainText(vt('validation.RETRIEVER_KB_MISSING', { node: 'retrieve' }))  // by its code
  await page.locator('.react-flow__node[data-id="retrieve"]').click(); await page.locator('#config-tab-settings').click()
  await expect(page.locator('#retriever-required')).toContainText(vt('editor.retrieverRequired'))
  await page.reload(); await expect(page.locator('.react-flow__node')).toHaveCount(4)
  await expect(page.locator('#validation-errors')).toHaveCount(0)  // shown once, not on every visit
  await page.goto('/workflows'); await page.locator('#new-wf').click(); await page.locator('#tpl-blank').click()
  await expect(page).toHaveURL(/\/workflows\/[^/]+$/); await expect(page.locator('.react-flow__node')).toHaveCount(2)
})

test('process templates: 20 built-ins, filters, badges, names in the UI language', async ({ page }) => {
  await login(page)
  await page.locator('#new-wf').click(); const g = page.locator('#template-gallery'); await expect(g).toBeVisible()
  await expect(g.locator('[data-testid=tpl-card][data-id^=builtin-]')).toHaveCount(20)  // includes new Dataset, Storage, Code, and Managed MCP templates
  await expect(g.locator('[data-id=builtin-support-agent]')).toBeVisible()
  await expect(g.locator('[data-id=builtin-ticket-intake] [data-testid=tpl-req-dataset]')).toBeVisible()
  await expect(g.locator('[data-id=builtin-storage-qa] [data-testid=tpl-req-storage]')).toBeVisible()
  await expect(g.locator('[data-id=builtin-code-transform] [data-testid=tpl-req-code]')).toBeVisible()
  await expect(g.locator('[data-id=builtin-refund-approval]')).toContainText(vt('templates.builtin.builtin-refund-approval.name'))  // the e2e browser runs in Vietnamese
  await expect(g.locator('[data-channel-logo]')).toHaveCount(0)  // the owner chose names without channel logos on cards

  // category and search filters
  await g.locator('[data-testid=tpl-cat-data]').click()
  await expect(g.locator('#tpl-blank')).toHaveCount(0)
  await expect(g.locator('[data-testid=tpl-card][data-id^=builtin-]')).toHaveCount(4)
  await expect(g.locator('[data-id=builtin-dataset-summary]')).toBeVisible()
  await g.locator('#tpl-search').fill(vt('templates.builtin.builtin-storage-qa.name'))
  await expect(g.locator('[data-testid=tpl-card][data-id^=builtin-]')).toHaveCount(1)
  await expect(g.locator('[data-id=builtin-storage-qa]')).toBeVisible()
  await g.locator('#tpl-search').fill('no-such-template-xyz')
  await expect(g.locator('#tpl-filter-empty')).toBeVisible()
  await g.locator('#tpl-filter-clear').click()
  await expect(g.locator('#tpl-blank')).toBeVisible()
  await expect(g.locator('[data-testid=tpl-card][data-id^=builtin-]')).toHaveCount(20)

  // desktop & mobile gallery snapshots (light and dark, no horizontal overflow)
  await page.setViewportSize({ width: 1280, height: 800 })
  await g.locator('[data-testid=tpl-cat-data]').click()
  await shot(page, 'template-gallery-desktop-light')
  await page.evaluate(() => document.documentElement.classList.add('dark'))
  await shot(page, 'template-gallery-desktop-dark')
  await page.evaluate(() => document.documentElement.classList.remove('dark'))
  await page.setViewportSize({ width: 390, height: 844 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await shot(page, 'template-gallery-mobile-light')
  await page.evaluate(() => document.documentElement.classList.add('dark'))
  await shot(page, 'template-gallery-mobile-dark')
  await page.evaluate(() => document.documentElement.classList.remove('dark'))
  await page.setViewportSize({ width: 1280, height: 800 })
  await g.locator('[data-testid=tpl-cat-all]').click()
  // a channel template opens with the Human node on that channel, not yet connected
  await g.locator('[data-id=builtin-social-post] button').first().click()
  await expect(page).toHaveURL(/\/workflows\/[^/]+$/); await expect(page.locator('.react-flow__node')).toHaveCount(7)
  await page.locator('.react-flow__node[data-id="editor"]').click(); await page.locator('#config-tab-settings').click()
  await expect(page.locator('#approval-not-connected')).toBeVisible()
  await expect(page.locator('#approval-channel')).toContainText(vt('approvals.notConnected'))  // translated, not the raw i18n key
  await expect(page.locator('#approval-channel')).not.toContainText('approvals.')
  // English UI (a new account, so the admin's language stays Vietnamese for parallel specs)
  const email = `tpl${Date.now()}@example.com`; await page.request.post('/api/auth/register', { data: { email, password: 'secret12' } })
  await signIn(page, email, 'secret12'); await page.goto('/workflows')
  await page.locator('#lang-switch').click(); await page.locator('[data-lang="en"]').click()
  await page.locator('#new-wf').click(); await expect(g.locator('[data-id=builtin-refund-approval]')).toContainText('Refund approval')
})

test('save as template strips secrets; export, import, use and delete', async ({ page }) => {
  const H = await login(page); const name = `Tpl ${Date.now()}`
  const wf = SIMPLE(`Src ${Date.now()}`)
  wf.nodes.splice(2, 0, N('call', 'tool', 430, { mode: 'http', url: 'https://x.example', credential_id: 'cred-xyz', headers: { Authorization: 'Bearer s3cret' }, output_field: 'answer' }))
  const wid = await newWorkflow(page, H, wf)
  await page.goto(`/workflows/${wid}`); await expect(page.locator('.react-flow__node')).toHaveCount(4)
  await page.locator('#more-btn').click(); await page.locator('#save-template-btn').click(); await expect(page.locator('#tpl-unsaved')).toHaveCount(0)
  await page.locator('#tpl-name').fill(name); await page.locator('#tpl-desc').fill('From e2e')
  await expect(page.locator('#tpl-scope')).toBeVisible()  // admin may share org-wide
  await page.locator('#tpl-save').click(); await expect(page.locator('#tpl-saved')).toBeVisible()
  await page.keyboard.press('Escape')

  await page.goto('/workflows'); await page.locator('#new-wf').click()
  const card = page.locator('[data-testid=tpl-card]', { hasText: name }); await expect(card).toBeVisible()
  const dl = page.waitForEvent('download'); await card.locator('[data-testid=tpl-export]').click()
  const file = await (await dl).path(); const text = readFileSync(file!, 'utf8')
  expect(text).toContain('superstep/template'); expect(text).not.toContain('s3cret'); expect(text).not.toContain('cred-xyz')

  // import the exported file back (a second copy), then a broken file shows the coded error
  await page.locator('#tpl-import-file').setInputFiles(file!)
  await expect(page.locator('[data-testid=tpl-card]', { hasText: name })).toHaveCount(2)
  await page.locator('#tpl-import-file').setInputFiles({ name: 'bad.json', mimeType: 'application/json', buffer: Buffer.from('{"format":"x"}') })
  await expect(page.locator('#tpl-error')).toBeVisible()

  // delete both copies through the type-the-name dialog
  for (let i = 0; i < 2; i++) {
    await page.locator('[data-testid=tpl-card]', { hasText: name }).first().locator('[data-testid=tpl-delete]').click()
    await confirmDelete(page, name)
  }
  await expect(page.locator('[data-testid=tpl-card]', { hasText: name })).toHaveCount(0)
})
