import { createHash } from 'node:crypto'
import { mkdirSync } from 'node:fs'
import { join } from 'node:path'
import { test, expect, type Page } from '@playwright/test'
import { login } from './helpers'

const pkceChallenge = (verifier: string) =>
  createHash('sha256').update(verifier, 'ascii').digest('base64url')

async function setTheme(page: Page, theme: 'light' | 'dark') {
  await page.evaluate(mode => {
    localStorage.setItem('theme', mode)
    localStorage.setItem('lang', 'en')
    document.documentElement.classList.toggle('dark', mode === 'dark')
  }, theme)
  await page.waitForTimeout(150)
}

async function capture(page: Page, name: string) {
  const dir = process.env.STUDIO_MCP_SHOTS_DIR
  if (!dir) return
  mkdirSync(dir, { recursive: true })
  await page.screenshot({ path: join(dir, name), fullPage: true })
}

test('studio mcp setup snippets and oauth consent lifecycle', async ({ page }) => {
  test.setTimeout(90_000)
  await page.setViewportSize({ width: 1440, height: 900 })
  await login(page)

  // 1. Settings -> Access tokens -> Studio MCP card
  await page.goto('/settings/tokens')
  await expect(page.locator('#studio-mcp-card')).toBeVisible()
  await expect(page.locator('#studio-mcp-endpoint')).toContainText('/mcp/studio')

  for (const clientId of ['claude_code', 'cursor', 'gemini', 'codex', 'chatgpt', 'claude_web'] as const) {
    await page.locator(`#studio-mcp-client-${clientId}`).click()
    await expect(page.locator('#studio-mcp-snippet')).toContainText(clientId === 'codex' ? '--studio' : '/mcp/studio')
  }

  // Creating a PAT auto-fills the PAT snippet
  const patName = `mcp-e2e-${Date.now()}`
  await page.locator('#token-name').fill(patName)
  await page.locator('#token-create').click()
  await page.locator('#studio-mcp-client-claude_code').click()
  await expect(page.locator('#studio-mcp-snippet')).toContainText('Bearer pat_')

  // 2. OAuth 2.1 DCR + /oauth/authorize consent screen
  const origin = await page.evaluate(() => window.location.origin)
  const redirectUri = `${origin}/settings/tokens`
  const regRes = await page.request.post('/api/oauth/register', {
    data: {
      client_name: 'ChatGPT E2E',
      redirect_uris: [redirectUri],
      scope: 'studio:read studio:write',
    },
  })
  expect(regRes.status()).toBe(201)
  const client = await regRes.json()

  const verifier = 'e2e_verifier_' + 'a'.repeat(42)
  const challenge = pkceChallenge(verifier)
  const authUrl = `/oauth/authorize?${new URLSearchParams({
    client_id: client.client_id,
    redirect_uri: redirectUri,
    response_type: 'code',
    scope: 'studio:read studio:write',
    code_challenge: challenge,
    code_challenge_method: 'S256',
    state: 'e2e-state',
  }).toString()}`

  await page.goto(authUrl)
  await expect(page.locator('#oauth-authorize')).toBeVisible()
  await expect(page.locator('#oauth-approve')).toBeVisible()
  await expect(page.locator('#oauth-authorize')).toContainText('ChatGPT E2E')
  await expect(page.locator('#oauth-authorize')).toContainText('studio:write')

  await setTheme(page, 'light')
  await capture(page, 'oauth-authorize-light.png')
  await setTheme(page, 'dark')
  await capture(page, 'oauth-authorize-dark.png')
  await setTheme(page, 'light')

  // Approve and exchange code
  await page.locator('#oauth-approve').click()
  await expect(page).toHaveURL(/\/settings\/tokens\?code=/)
  const code = new URL(page.url()).searchParams.get('code')!
  expect(code).toBeTruthy()

  const tokRes = await page.request.post('/api/oauth/token', {
    form: {
      grant_type: 'authorization_code',
      code,
      redirect_uri: redirectUri,
      client_id: client.client_id,
      code_verifier: verifier,
    },
  })
  expect(tokRes.status()).toBe(200)
  const tokBody = await tokRes.json()
  expect(tokBody.access_token).toMatch(/^oat_/)

  // Verify the OAuth token authenticates /mcp/studio
  const mcpRes = await page.request.post('/mcp/studio', {
    headers: {
      Authorization: `Bearer ${tokBody.access_token}`,
      Accept: 'application/json, text/event-stream',
      'Content-Type': 'application/json',
    },
    data: {
      jsonrpc: '2.0',
      id: 1,
      method: 'tools/list',
      params: {},
    },
  })
  expect(mcpRes.status()).toBe(200)

  // 3. Connected AI Apps card in Settings (light & dark screenshots) -> revoke via ConfirmDeleteDialog
  await page.goto('/settings/tokens')
  await expect(page.locator('#oauth-apps-card')).toContainText('ChatGPT E2E')
  await setTheme(page, 'light')
  await capture(page, 'studio-mcp-settings-light.png')
  await setTheme(page, 'dark')
  await capture(page, 'studio-mcp-settings-dark.png')
  await setTheme(page, 'light')

  const row = page.locator('#oauth-apps-card div', { hasText: 'ChatGPT E2E' }).first()
  await row.locator('button[id^="oauth-app-revoke-"]').click()
  const dialog = page.locator('[data-slot="alert-dialog-content"]')
  await expect(dialog).toBeVisible()
  await dialog.locator('input').fill('ChatGPT E2E')
  await dialog.locator('[data-slot="alert-dialog-footer"] button').last().click()
  await expect(dialog).toBeHidden()
  await expect(page.locator('#oauth-apps-card')).not.toContainText('ChatGPT E2E')

  // Revoked token is rejected on /mcp/studio
  const revokedRes = await page.request.post('/mcp/studio', {
    headers: {
      Authorization: `Bearer ${tokBody.access_token}`,
      Accept: 'application/json, text/event-stream',
      'Content-Type': 'application/json',
    },
    data: { jsonrpc: '2.0', id: 2, method: 'tools/list', params: {} },
  })
  expect(revokedRes.status()).toBe(401)
})
