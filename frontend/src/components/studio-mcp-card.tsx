import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Check, Copy, Cpu, ShieldAlert } from 'lucide-react'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import {
  CodeBlock,
  CodeBlockActions,
  CodeBlockContent,
  CodeBlockCopyButton,
  CodeBlockHeader,
} from '@/components/ui/code-block'
import { STUDIO_MCP_CLIENTS, type StudioMcpClientId, studioMcpSnippet } from '@/lib/studio-mcp'

export function StudioMcpCard({ token, readOnly }: { token?: string; readOnly?: boolean }) {
  const { t } = useTranslation()
  const [selected, setSelected] = useState<StudioMcpClientId>('claude_code')
  const [copiedUrl, setCopiedUrl] = useState(false)

  const origin = window.location.origin
  const endpoint = `${origin}/mcp/studio`
  const client = STUDIO_MCP_CLIENTS.find(item => item.id === selected) ?? STUDIO_MCP_CLIENTS[0]
  const snippet = studioMcpSnippet(selected, origin, token)

  const copyEndpoint = async () => {
    try {
      await navigator.clipboard.writeText(endpoint)
      setCopiedUrl(true)
      window.setTimeout(() => setCopiedUrl(false), 1600)
    } catch {
      /* ignore clipboard denial in headless tests */
    }
  }

  return (
    <Card id="studio-mcp-card">
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle className="flex items-center gap-2">
            <Cpu className="size-4 text-primary" />
            <span>{t('studioMcp.title')}</span>
          </CardTitle>
          <Badge variant="outline">
            {client.auth === 'oauth' ? t('studioMcp.authBadgeOAuth') : t('studioMcp.authBadgePat')}
          </Badge>
        </div>
        <CardDescription>{t('studioMcp.intro')}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        {readOnly && (
          <Alert variant="warning" id="studio-mcp-readonly">
            <ShieldAlert />
            <AlertDescription>{t('studioMcp.readOnlyNote')}</AlertDescription>
          </Alert>
        )}

        <div className="space-y-1.5">
          <div className="text-xs font-medium text-muted-foreground">{t('studioMcp.endpoint')}</div>
          <div className="flex items-center gap-2">
            <code
              id="studio-mcp-endpoint"
              className="flex-1 truncate rounded-md border bg-muted px-3 py-2 font-mono text-xs text-foreground"
            >
              {endpoint}
            </code>
            <Button
              type="button"
              variant="outline"
              size="sm"
              id="studio-mcp-copy-url"
              onClick={copyEndpoint}
            >
              {copiedUrl ? <Check className="size-3.5" /> : <Copy className="size-3.5" />}
              <span>{copiedUrl ? t('studioMcp.copied') : t('studioMcp.copyEndpoint')}</span>
            </Button>
          </div>
        </div>

        <div className="space-y-2">
          <CodeBlock size="sm">
            <CodeBlockHeader className="flex-wrap gap-y-1.5 border-b border-border/60 bg-muted/40 pb-2.5">
              <div className="flex flex-wrap items-center gap-1" role="tablist" aria-label={t('studioMcp.title')}>
                {STUDIO_MCP_CLIENTS.map(item => (
                  <Button
                    key={item.id}
                    type="button"
                    size="xs"
                    role="tab"
                    aria-selected={item.id === selected}
                    variant={item.id === selected ? 'default' : 'ghost'}
                    id={`studio-mcp-client-${item.id}`}
                    onClick={() => setSelected(item.id)}
                  >
                    {item.label}
                  </Button>
                ))}
              </div>
              <CodeBlockActions className="gap-2">
                {client.filename && (
                  <span className="hidden font-mono text-xs text-muted-foreground sm:inline">
                    {client.filename}
                  </span>
                )}
                <CodeBlockCopyButton
                  id="studio-mcp-copy-snippet"
                  value={snippet}
                  title={t('studioMcp.copySnippet')}
                />
              </CodeBlockActions>
            </CodeBlockHeader>
            <CodeBlockContent id="studio-mcp-snippet" wrap>{snippet}</CodeBlockContent>
          </CodeBlock>
          <p className="text-xs text-muted-foreground">
            {client.auth === 'oauth'
              ? t('studioMcp.authOAuthHint')
              : token
                ? t('studioMcp.authPatWithCreated')
                : t('studioMcp.authPatHint')}
          </p>
        </div>
      </CardContent>
    </Card>
  )
}
