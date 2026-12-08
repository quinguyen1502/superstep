import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router-dom'
import { AlertCircle, ArrowUpRight, Loader2, ShieldCheck } from 'lucide-react'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { api } from '@/lib/api'

type AuthorizeInfo = {
  client_id: string
  client_name: string
  redirect_host: string
  scopes: string[]
  resource?: string | null
  state?: string | null
}

type DecisionResult = {
  redirect_to: string
}

export function OAuthAuthorizePage() {
  const { t } = useTranslation()
  const [params] = useSearchParams()
  const [info, setInfo] = useState<AuthorizeInfo | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [redirecting, setRedirecting] = useState(false)

  const clientId = params.get('client_id') || ''
  const redirectUri = params.get('redirect_uri') || ''
  const responseType = params.get('response_type') || 'code'
  const scope = params.get('scope') || ''
  const codeChallenge = params.get('code_challenge') || ''
  const codeChallengeMethod = params.get('code_challenge_method') || 'S256'
  const state = params.get('state') || undefined
  const resource = params.get('resource') || undefined
  const requestKey = params.toString()

  useEffect(() => {
    let active = true
    const qs = new URLSearchParams({
      client_id: clientId,
      redirect_uri: redirectUri,
      response_type: responseType,
      code_challenge: codeChallenge,
      code_challenge_method: codeChallengeMethod,
    })
    if (scope) qs.set('scope', scope)
    if (state) qs.set('state', state)
    if (resource) qs.set('resource', resource)

    api<AuthorizeInfo>(`/api/oauth/authorize/info?${qs.toString()}`)
      .then(data => { if (active) { setInfo(data); setError('') } })
      .catch((err: any) => { if (active) { setInfo(null); setError(err?.message || t('errors.OAUTH_REQUEST_INVALID')) } })
    return () => { active = false }
  }, [requestKey, clientId, redirectUri, responseType, scope, codeChallenge, codeChallengeMethod, state, resource, t])

  const loading = !info && !error && !redirecting

  const submitDecision = async (decision: 'approve' | 'deny') => {
    setError('')
    setBusy(true)
    try {
      const res = await api<DecisionResult>('/api/oauth/authorize/decision', {
        method: 'POST',
        json: {
          decision,
          client_id: clientId,
          redirect_uri: redirectUri,
          response_type: responseType,
          scope: scope || undefined,
          code_challenge: codeChallenge,
          code_challenge_method: codeChallengeMethod,
          state,
          resource,
        },
      })
      setRedirecting(true)
      window.location.assign(res.redirect_to)
    } catch (err: any) {
      setError(err?.message || t('errors.OAUTH_REQUEST_INVALID'))
      setBusy(false)
    }
  }

  return (
    <div id="oauth-authorize" className="min-h-screen flex items-center justify-center p-4 bg-background">
      <Card className="w-full max-w-lg">
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <ShieldCheck className="size-5 text-primary" />
            <span>{t('oauthAuth.title')}</span>
          </CardTitle>
          <CardDescription>
            {info ? t('oauthAuth.intro', { client: info.client_name }) : t('oauthAuth.loading')}
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          {error && (
            <Alert variant="destructive" id="oauth-authorize-error">
              <AlertCircle />
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          )}

          {loading && (
            <div className="flex items-center gap-2 text-sm text-muted-foreground py-4">
              <Loader2 className="size-4 animate-spin" />
              <span>{t('oauthAuth.loading')}</span>
            </div>
          )}

          {redirecting && info && (
            <Alert id="oauth-authorize-redirecting">
              <Loader2 className="size-4 animate-spin" />
              <AlertDescription>{t('oauthAuth.redirecting', { client: info.client_name })}</AlertDescription>
            </Alert>
          )}

          {!loading && info && !redirecting && (
            <>
              <div className="rounded-md border bg-muted/40 p-3 space-y-2 text-sm">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-muted-foreground">{t('oauthAuth.clientId')}</span>
                  <code className="font-mono text-xs text-foreground">{info.client_id}</code>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-muted-foreground">{t('oauthAuth.redirectTo')}</span>
                  <span className="inline-flex items-center gap-1 font-mono text-xs text-foreground">
                    {info.redirect_host}
                    <ArrowUpRight className="size-3" />
                  </span>
                </div>
              </div>

              <div className="space-y-2">
                <div className="text-xs font-medium text-muted-foreground">{t('oauthAuth.requestedScopes')}</div>
                <div className="space-y-2">
                  {info.scopes.map(item => (
                    <div key={item} className="flex items-start gap-2 rounded-md border p-2.5">
                      <Badge variant="secondary" className="font-mono text-xs shrink-0">{item}</Badge>
                      <span className="text-xs text-muted-foreground">
                        {item === 'studio:write' ? t('oauthAuth.scopeWrite') : t('oauthAuth.scopeRead')}
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              <Alert>
                <ShieldCheck />
                <AlertDescription>{t('oauthAuth.safetyNote')}</AlertDescription>
              </Alert>

              <div className="flex items-center justify-end gap-2 pt-2">
                <Button
                  type="button"
                  variant="outline"
                  id="oauth-deny"
                  disabled={busy}
                  onClick={() => submitDecision('deny')}
                >
                  {t('oauthAuth.deny')}
                </Button>
                <Button
                  type="button"
                  id="oauth-approve"
                  disabled={busy}
                  onClick={() => submitDecision('approve')}
                >
                  {busy && <Loader2 className="animate-spin" />}
                  <span>{t('oauthAuth.approve')}</span>
                </Button>
              </div>
            </>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
