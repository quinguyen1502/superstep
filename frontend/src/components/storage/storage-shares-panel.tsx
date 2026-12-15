import { useEffect, useRef, useState, type MouseEvent } from 'react'
import { FolderOpen, FileText, Link2, RotateCw, Trash2, TriangleAlert } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Dialog, DialogContent } from '@/components/ui/dialog'
import { useConfirmDelete } from '@/components/use-confirm-delete'
import { api } from '@/lib/api'
import { fmtDate } from '@/lib/i18n'
import { storageAccessLost, type StoragePage } from '@/lib/storage'
import {
  collectionSharesUrl,
  storageShareUrl,
  type StorageShare,
  type StorageShareCreated,
  type StorageShareCreateInput,
} from '@/lib/storage-shares'
import { StorageShareCreateDialog, StorageShareLinkDialog, StorageShareRotateDialog } from './storage-share-dialogs'

type ShareDialog =
  | { kind: 'create' }
  | { kind: 'rotate'; share: StorageShare }
  | { kind: 'link'; url: string; rotated: boolean }

export function StorageSharesPanel({
  collectionId,
  collectionName,
  revision = 0,
  onAccessLost,
}: {
  collectionId: string
  collectionName: string
  revision?: number
  onAccessLost: (error: Error) => void
}) {
  const { t } = useTranslation()
  const path = collectionSharesUrl(collectionId)
  const [page, setPage] = useState<StoragePage<StorageShare> | null>(null)
  const [listError, setListError] = useState('')
  const [loading, setLoading] = useState(true)
  const [request, setRequest] = useState({ offset: 0, seq: 0 })
  const [dialog, setDialog] = useState<ShareDialog>()
  const [dialogError, setDialogError] = useState('')
  const [saving, setSaving] = useState(false)
  const [notice, setNotice] = useState('')
  const dialogTrigger = useRef<HTMLButtonElement>(null)
  const createTrigger = useRef<HTMLButtonElement>(null)
  const revokeTrigger = useRef<HTMLButtonElement>(null)
  const confirm = useConfirmDelete('storage-share-revoke', () => {
    requestAnimationFrame(() => {
      const trigger = revokeTrigger.current
      if (trigger?.isConnected) trigger.focus()
      else createTrigger.current?.focus()
    })
  })

  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    setListError('')
    void api<StoragePage<StorageShare>>(`${path}?offset=${request.offset}`, { signal: controller.signal }).then(
      next => {
        if (controller.signal.aborted) return
        setPage(previous =>
          request.offset === 0 || !previous
            ? next
            : {
                ...next,
                items: [
                  ...previous.items,
                  ...next.items.filter(share => !previous.items.some(item => item.id === share.id)),
                ],
              },
        )
        setLoading(false)
      },
      (failure: Error) => {
        if (controller.signal.aborted) return
        if (storageAccessLost(failure)) {
          confirm.close()
          onAccessLost(failure)
          return
        }
        setListError(failure.message || t('errors.INTERNAL_ERROR'))
        setLoading(false)
      },
    )
    return () => controller.abort()
  }, [onAccessLost, path, request, revision, t])

  function reload(offset = 0) {
    setListError('')
    setLoading(true)
    setRequest(previous => ({ offset, seq: previous.seq + 1 }))
  }

  function open(event: MouseEvent<HTMLButtonElement>, next: ShareDialog) {
    dialogTrigger.current = event.currentTarget
    setDialogError('')
    setNotice('')
    setDialog(next)
  }

  function close() {
    if (!saving) setDialog(undefined)
  }

  async function issue(share?: StorageShare, input?: StorageShareCreateInput) {
    setSaving(true)
    setDialogError('')
    try {
      const endpoint = share ? `${path}/${encodeURIComponent(share.id)}/rotate` : path
      const created = await api<StorageShareCreated>(endpoint, { method: 'POST', json: input })
      setDialog({ kind: 'link', url: storageShareUrl(created.token), rotated: Boolean(share) })
      reload()
    } catch (failure) {
      if (failure instanceof Error && storageAccessLost(failure)) {
        setDialog(undefined)
        onAccessLost(failure)
        return
      }
      setDialogError(failure instanceof Error ? failure.message : t('errors.INTERNAL_ERROR'))
    } finally {
      setSaving(false)
    }
  }

  function askRevoke(event: MouseEvent<HTMLButtonElement>, share: StorageShare) {
    revokeTrigger.current = event.currentTarget
    setNotice('')
    confirm.ask({
      name: share.name,
      title: t('storage.share.revoke'),
      description: t('storage.share.revokeHelp'),
      confirmLabel: t('storage.share.revokeAction'),
      onConfirm: async () => {
        try {
          await api(`${path}/${encodeURIComponent(share.id)}`, { method: 'DELETE' })
          setPage(previous => previous && { ...previous, items: previous.items.filter(item => item.id !== share.id) })
          setNotice(t('storage.share.revoked'))
          reload()
        } catch (failure) {
          if (failure instanceof Error && storageAccessLost(failure)) {
            confirm.close()
            onAccessLost(failure)
            return
          }
          throw failure
        }
      },
    })
  }

  return <section className="grid min-w-0 gap-3">
    <div className="flex flex-wrap items-center justify-between gap-2">
      <div>
        <h3 className="font-medium">{t('storage.share.heading')}</h3>
        <p className="text-sm text-muted-foreground">{t('storage.share.help')}</p>
      </div>
      <Button ref={createTrigger} type="button" variant="outline" onClick={event => open(event, { kind: 'create' })}>
        <Link2 />{t('storage.share.create')}
      </Button>
    </div>

    {notice && <p role="status" className="text-sm text-muted-foreground">{notice}</p>}
    {loading && <p role="status" className="text-sm text-muted-foreground">{t('common.loading')}</p>}

    {listError && <Alert variant="destructive">
      <TriangleAlert />
      <AlertDescription className="flex flex-wrap items-center justify-between gap-2">
        <span>{listError}</span>
        <Button type="button" variant="outline" onClick={() => reload(request.offset)}>{t('common.retry')}</Button>
      </AlertDescription>
    </Alert>}

    {!loading && !listError && page?.items.length === 0 && (
      <p className="text-sm text-muted-foreground">{t('storage.share.none')}</p>
    )}

    {page?.items.map(share => <div key={share.id} className="flex min-w-0 flex-wrap items-center justify-between gap-2 rounded-md border p-3">
      <div className="min-w-0 space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <p className="font-medium wrap-anywhere">{share.name}</p>
          <Badge variant="outline" className="gap-1">
            {share.scope === 'file' ? <FileText className="size-3" /> : <FolderOpen className="size-3" />}
            <span>
              {share.scope === 'file'
                ? (share.file_name ? t('storage.share.scopeFileNamed', { name: share.file_name }) : t('storage.share.scopeFile'))
                : t('storage.share.scopeCollection')}
            </span>
          </Badge>
          {!share.available && <Badge variant="warning">{t(share.expired ? 'storage.share.expiredBadge' : 'storage.share.unavailableBadge')}</Badge>}
        </div>
        <p className="text-xs text-muted-foreground">
          {share.expires_at != null
            ? t(share.expired ? 'storage.share.expiredOn' : 'storage.share.expiresOn', { date: fmtDate(share.expires_at) })
            : t('storage.share.neverExpires')}
        </p>
      </div>
      <div className="flex shrink-0 items-center gap-1">
        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          aria-label={t('storage.share.rotateNamed', { name: share.name })}
          title={t('storage.share.rotate')}
          disabled={!share.available}
          onClick={event => open(event, { kind: 'rotate', share })}
        >
          <RotateCw />
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          className="text-destructive"
          aria-label={t('storage.share.revokeNamed', { name: share.name })}
          title={t('storage.share.revoke')}
          onClick={event => askRevoke(event, share)}
        >
          <Trash2 />
        </Button>
      </div>
    </div>)}

    {page?.next_offset != null && <Button
      type="button"
      variant="outline"
      className="justify-self-start"
      disabled={loading || Boolean(listError)}
      onClick={() => { if (page.next_offset != null) reload(page.next_offset) }}
    >
      {t('storage.share.more')}
    </Button>}

    <Dialog open={Boolean(dialog)} onOpenChange={next => { if (!next) close() }}>
      {dialog && <DialogContent
        className="flex max-h-[calc(100dvh-2rem)] min-w-0 flex-col sm:max-w-lg"
        onCloseAutoFocus={event => {
          event.preventDefault()
          const trigger = dialogTrigger.current
          if (trigger?.isConnected && !trigger.disabled) trigger.focus()
          else createTrigger.current?.focus()
        }}
      >
        {dialog.kind === 'create' && <StorageShareCreateDialog
          collectionId={collectionId}
          collectionName={collectionName}
          saving={saving}
          error={dialogError}
          onClearError={() => setDialogError('')}
          onAccessLost={onAccessLost}
          onCreate={input => { void issue(undefined, input) }}
          onClose={close}
        />}
        {dialog.kind === 'rotate' && <StorageShareRotateDialog
          share={dialog.share}
          saving={saving}
          error={dialogError}
          onConfirm={() => { void issue(dialog.share) }}
          onClose={close}
        />}
        {dialog.kind === 'link' && <StorageShareLinkDialog url={dialog.url} rotated={dialog.rotated} />}
      </DialogContent>}
    </Dialog>

    {confirm.dialog}
  </section>
}
