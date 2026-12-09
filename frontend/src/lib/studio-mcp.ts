export type StudioMcpClientId = 'claude_code' | 'cursor' | 'gemini' | 'codex' | 'chatgpt' | 'claude_web'

export interface StudioMcpClient {
  id: StudioMcpClientId
  label: string
  auth: 'pat' | 'oauth'
  filename?: string
}

export const STUDIO_MCP_CLIENTS: StudioMcpClient[] = [
  { id: 'claude_code', label: 'Claude Code', auth: 'pat' },
  { id: 'cursor', label: 'Cursor', auth: 'pat', filename: '.cursor/mcp.json' },
  { id: 'gemini', label: 'Gemini CLI', auth: 'pat', filename: '~/.gemini/settings.json' },
  { id: 'codex', label: 'Codex', auth: 'pat', filename: '~/.codex/config.toml' },
  { id: 'chatgpt', label: 'ChatGPT', auth: 'oauth' },
  { id: 'claude_web', label: 'Claude Web', auth: 'oauth' },
]

export function studioMcpSnippet(client: StudioMcpClientId, origin: string, token?: string): string {
  const base = origin.replace(/\/$/, '')
  const endpoint = `${base}/mcp/studio`
  const pat = token || '<pat_...>'

  switch (client) {
    case 'claude_code':
      return `claude mcp add --transport http superstep-studio "${endpoint}" \\\n  --header "Authorization: Bearer ${pat}"`
    case 'cursor':
      return JSON.stringify({
        mcpServers: {
          'superstep-studio': {
            url: endpoint,
            headers: { Authorization: `Bearer ${pat}` },
          },
        },
      }, null, 2)
    case 'gemini':
      return JSON.stringify({
        mcpServers: {
          'superstep-studio': {
            httpUrl: endpoint,
            headers: { Authorization: `Bearer ${pat}` },
          },
        },
      }, null, 2)
    case 'codex':
      return [
        '[mcp_servers.superstep_studio]',
        'command = "superstep"',
        `args = ["mcp", "--studio", "--url", "${base}"]`,
        '',
        '[mcp_servers.superstep_studio.env]',
        `SUPERSTEP_TOKEN = "${pat}"`,
      ].join('\n')
    case 'chatgpt':
      return [
        `Server URL: ${endpoint}`,
        'Authentication: OAuth 2.1 (PKCE)',
        `Discovery: ${base}/.well-known/oauth-protected-resource/mcp/studio`,
      ].join('\n')
    case 'claude_web':
      return [
        `Remote MCP URL: ${endpoint}`,
        'Authentication: OAuth 2.1 (Dynamic Client Registration + PKCE)',
        `Discovery: ${base}/.well-known/oauth-protected-resource/mcp/studio`,
      ].join('\n')
  }
}
