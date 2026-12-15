import { useCallback, useEffect, useId, useState, type FormEvent } from 'react'
import { Check, Copy, Plus, RotateCw, Trash2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { useConfirmDelete } from '@/components/use-confirm-delete'
import { api } from '@/lib/api'
import { fmtDate } from '@/lib/i18n'
import {
  collectionTokensUrl, storageAccessLost, storageGrantPermissions,
  type StorageApiToken, type StorageApiTokenCreated, type StorageGrantPermission,
} from '@/lib/storage'

export function StorageTokensPanel({ collectionId, onAccessLost }: {
  collectionId: string
  onAccessLost: (error: Error) => void
}) {
  const { t } = useTranslation()
  const id = useId()
  const confirm = useConfirmDelete('storage-token-revoke')
  const [tokens, setTokens] = useState<StorageApiToken[] | null>(null)
  const [name, setName] = useState('')
  const [permission, setPermission] = useState<StorageGrantPermission>('read')
  const [allowDelete, setAllowDelete] = useState(false)
  const [secret, setSecret] = useState('')
  const [copied, setCopied] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const baseUrl = collectionTokensUrl(collectionId)

  const load = useCallback(async () => {
    const data = await api<{ items: StorageApiToken[] }>(baseUrl)
    setTokens(data.items)
  }, [baseUrl])

  useEffect(() => {
    setSecret('')
    setCopied(false)
    setError('')
    void load().catch((failure: Error) => {
      if (storageAccessLost(failure)) {
        setTokens(null)
        confirm.close()
        onAccessLost(failure)
        return
      }
      setError(failure.message)
    })
  }, [load, onAccessLost])

  function reveal(token: string) {
    setSecret(token)
    setCopied(false)
  }

  async function mutate(run: () => Promise<void>) {
    setBusy(true)
    setError('')
    try {
      await run()
      await load()
    } catch (failure) {
      if (failure instanceof Error && storageAccessLost(failure)) {
        setTokens(null)
        confirm.close()
        onAccessLost(failure)
        return
      }
      setError(failure instanceof Error ? failure.message : t('errors.INTERNAL_ERROR'))
    } finally {
      setBusy(false)
    }
  }

  async function createToken(event: FormEvent) {
    event.preventDefault()
    if (!name.trim() || busy) return
    await mutate(async () => {
      const created = await api<StorageApiTokenCreated>(baseUrl, {
        method: 'POST',
        json: { name: name.trim(), permission, allow_delete: allowDelete },
      })
      setName('')
      reveal(created.token)
    })
  }

  function askRevoke(token: StorageApiToken) {
    confirm.ask({
      name: token.name,
      title: t('storage.tokens.revoke'),
      description: t('storage.tokens.revokeDescription'),
      confirmLabel: t('storage.tokens.revoke'),
      onConfirm: async () => {
        try {
          await api(`${baseUrl}/${encodeURIComponent(token.id)}`, { method: 'DELETE' })
          await load()
        } catch (failure) {
          if (failure instanceof Error && storageAccessLost(failure)) {
            setTokens(null)
            confirm.close()
            onAccessLost(failure)
            return
          }
          throw failure
        }
      },
    })
  }

  return <section className="max-w-2xl space-y-4 border-t pt-6" aria-label={t('storage.tokens.heading')}>
    <div className="space-y-1">
      <h3 className="font-medium">{t('storage.tokens.heading')}</h3>
      <p className="text-xs text-muted-foreground">{t('storage.tokens.help')}</p>
    </div>

    {!tokens && !error && <p role="status" className="text-sm text-muted-foreground">{t('common.loading')}</p>}

    {tokens && <>
      {!tokens.length && <p className="text-sm text-muted-foreground">{t('storage.tokens.none')}</p>}
      {tokens.length > 0 && <div className="space-y-2">
        {tokens.map(item => <div key={item.id} className="flex items-center justify-between gap-2 rounded-md border p-2.5">
          <div className="min-w-0">
            <p className="wrap-anywhere font-medium">{item.name}</p>
            <p className="text-xs text-muted-foreground">
              <span className="font-mono">{item.prefix}…</span> · {t(`storage.permissions.${item.permission}`)}
              {item.allow_delete ? ` · ${t('storage.tokens.allowDelete')}` : ''} · {fmtDate(item.created)}
            </p>
          </div>
          <div className="flex shrink-0 items-center gap-1">
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              aria-label={t('storage.tokens.rotateNamed', { name: item.name })}
              title={t('storage.tokens.rotate')}
              disabled={busy}
              onClick={() => void mutate(async () => {
                const rotated = await api<StorageApiTokenCreated>(`${baseUrl}/${encodeURIComponent(item.id)}/rotate`, { method: 'POST' })
                reveal(rotated.token)
              })}
            >
              <RotateCw />
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              className="text-destructive"
              aria-label={t('storage.tokens.revokeNamed', { name: item.name })}
              title={t('storage.tokens.revoke')}
              disabled={busy}
              onClick={() => askRevoke(item)}
            >
              <Trash2 />
            </Button>
          </div>
        </div>)}
      </div>}

      <form className="space-y-3" onSubmit={createToken}>
        <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
          <div className="flex min-w-0 flex-1 flex-col gap-1.5">
            <Label htmlFor={`${id}-token-name`}>{t('storage.tokens.name')}</Label>
            <Input
              id={`${id}-token-name`}
              value={name}
              maxLength={80}
              disabled={busy}
              required
              onChange={event => setName(event.target.value)}
            />
          </div>
          <div className="flex flex-col gap-1.5 sm:w-44">
            <Label htmlFor={`${id}-token-permission`}>{t('storage.permissionLabel')}</Label>
            <Select disabled={busy} value={permission} onValueChange={v => setPermission(v as StorageGrantPermission)}>
              <SelectTrigger id={`${id}-token-permission`} className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {storageGrantPermissions.map(level => (
                  <SelectItem key={level} value={level}>{t(`storage.permissions.${level}`)}</SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <Button type="submit" disabled={busy || !name.trim()}>
            <Plus />{t('storage.tokens.create')}
          </Button>
        </div>
        <Label className="flex items-center gap-2">
          <Checkbox id={`${id}-token-delete`} checked={allowDelete} disabled={busy}
            onCheckedChange={value => setAllowDelete(value === true)} />
          <span>{t('storage.tokens.allowDelete')}</span>
        </Label>
      </form>

      {secret && <div className="space-y-2 rounded-md border p-3">
        <Label htmlFor={`${id}-secret`}>{t('storage.tokens.secret')}</Label>
        <p className="text-xs text-muted-foreground">{t('storage.tokens.once')}</p>
        <div className="flex gap-2">
          <Input id={`${id}-secret`} value={secret} readOnly className="min-w-0 font-mono text-xs" />
          <Button type="button" variant="outline" size="icon" aria-label={t('storage.tokens.copy')} onClick={async () => {
            try { await navigator.clipboard.writeText(secret); setCopied(true) }
            catch { setError(t('storage.tokens.copyFailed')) }
          }}>
            {copied ? <Check /> : <Copy />}
          </Button>
        </div>
      </div>}
    </>}

    {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
    {confirm.dialog}
  </section>
}
