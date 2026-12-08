import { expect, test } from '@playwright/test'
import { login, N, newWorkflow } from './helpers'

const environments = [
  {
    language: 'python',
    label: 'Python',
    name: 'Excel processing',
    packages: 'openpyxl==3.1.5',
    code: 'import openpyxl\ndef main(state):\n    return openpyxl.__version__',
    result: '3.1.5',
  },
  {
    language: 'typescript',
    label: 'TypeScript',
    name: 'Input validation',
    packages: 'npm:zod@3.25.76\njsr:@std/assert@1.0.14',
    code: [
      'import { z } from "npm:zod@3.25.76"',
      'import { assertEquals } from "jsr:@std/assert@1.0.14"',
      'export function main(state: State) {',
      '  const message: string = z.string().parse("Validated in TypeScript")',
      '  assertEquals(message.length, 23)',
      '  return message',
      '}',
    ].join('\n'),
    result: 'Validated in TypeScript',
  },
]

for (const { language, label, name, packages, code, result } of environments) {
  test(`admin builds a ${label} environment and a Code node tests and runs with its saved version`, async ({ page }, testInfo) => {
    test.skip(process.env.STUDIO_ENABLE_CODE_ENVIRONMENTS !== '1', 'Requires the opt-in Docker package builder')
    test.setTimeout(150_000)
    const headers = await login(page)
    await page.addInitScript(() => {
      localStorage.setItem('lang', 'en')
      localStorage.setItem('theme', 'light')
    })

    await page.goto('/settings/users')
    const card = page.locator('#code-environments-card')
    await card.getByRole('button', { name: 'Build version' }).click()
    const dialog = page.getByRole('dialog')
    await dialog.getByLabel('Environment name').fill(name)
    await dialog.getByRole('combobox', { name: 'Build language' }).click()
    await page.getByRole('option', { name: label, exact: true }).click()
    await dialog.getByLabel('Package specifications').fill(packages)
    await dialog.screenshot({ path: testInfo.outputPath('code-environment-build-light.png') })
    await dialog.getByRole('button', { name: 'Build version' }).click()

    const versionName = `${name} · v1`
    const version = card.getByTestId('code-environment-version').filter({ hasText: versionName })
    await expect(version.getByText('Ready', { exact: true })).toBeVisible({ timeout: 90_000 })
    await card.screenshot({ path: testInfo.outputPath('code-environments-light.png') })
    const { enabled, items } = (await (await page.request.get('/api/code/environments/admin', { headers })).json()).data
    expect(enabled).toBe(true)
    const built = items.find((item: { name: string; language: string; version: number }) =>
      item.name === name && item.language === language && item.version === 1)
    expect(built?.id).toMatch(/^[a-f0-9]{32}$/)

    const wid = await newWorkflow(page, headers, {
      name: `Check ${label} packages`,
      state: [{ name: 'out', type: 'string' }],
      nodes: [
        N('s', 'start', 40),
        N('c', 'tool', 300, { label: 'Check package', mode: 'code', language, code, output_field: 'out' }),
        N('e', 'end', 560),
      ],
      edges: [{ id: '1', source: 's', target: 'c' }, { id: '2', source: 'c', target: 'e' }],
    })
    const panel = page.locator('#config-panel')
    const picker = panel.getByRole('combobox', { name: 'Environment', exact: true })
    const editor = panel.getByRole('textbox', { name: 'Code', exact: true })
    const selectNode = async () => {
      await page.locator('.react-flow__node[data-id="c"]').click()
      await page.locator('#config-tab-settings').click()
    }
    await page.goto(`/workflows/${wid}`)
    await selectNode()
    await expect(page.locator('#tool-mode')).toHaveText(`Code (${label})`)
    await picker.click()
    await page.getByRole('option', { name: versionName }).click()
    await expect(picker).toHaveText(versionName)
    await expect(editor).toHaveAttribute('data-language', language)
    await expect(panel.locator('#code-source-label')).toBeVisible()
    expect(await picker.evaluate(el => Boolean(
      el.compareDocumentPosition(document.getElementById('code-source-label')!) & Node.DOCUMENT_POSITION_FOLLOWING,
    ))).toBe(true)
    await picker.scrollIntoViewIfNeeded()
    await panel.screenshot({ path: testInfo.outputPath('code-node-environment-light.png') })

    await page.locator('#code-test').click()
    await expect(page.locator('#code-test-result')).toContainText(result, { timeout: 30_000 })
    await page.locator('#save-btn').click()
    await expect(page.locator('#unsaved-badge')).toHaveCount(0)
    const saved = await page.request.get(`/api/workflows/${wid}`, { headers })
    const binding = (await saved.json()).data.nodes.find((node: { id: string }) => node.id === 'c').data.environment_version_id
    expect(binding).toBe(built.id)

    await page.locator('#run-btn').click()
    await expect(page.locator('#trace-summary')).toHaveAttribute('data-status', 'ok', { timeout: 30_000 })
    const runs = (await (await page.request.get(`/api/workflows/${wid}/runs`, { headers })).json()).data
    expect(runs[0].final_state.out).toBe(result)

    await page.goto(`/workflows/${wid}?theme=dark`)
    await expect(page.locator('html')).toHaveClass(/dark/)
    await selectNode()
    await expect(picker).toHaveText(versionName)
    await expect(editor).toHaveAttribute('data-language', language)
    await picker.scrollIntoViewIfNeeded()
    await panel.screenshot({ path: testInfo.outputPath('code-node-environment-dark.png') })
  })
}
