import { useCallback, useEffect, useId, useRef, useState, type FormEvent } from 'react'
import { Check, Copy, Link2, RotateCw, TriangleAlert } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { DialogBody, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { api } from '@/lib/api'
import { collectionUrl, storageAccessLost, type StorageFile, type StoragePage } from '@/lib/storage'
import type { StorageShare, StorageShareCreateInput, StorageShareScope } from '@/lib/storage-shares'

const EXPIRY_OPTIONS = ['never', '24', '168', '720', '2160'] as const
type ExpiryChoice = (typeof EXPIRY_OPTIONS)[number]

function expiryHours(choice: ExpiryChoice): number | null {
  return choice === 'never' ? null : Number(choice)
}

export function StorageShareCreateDialog({
  collectionId,
  collectionName,
  initialFile,
  saving,
  error,
  onClearError,
  onAccessLost,
  onCreate,
  onClose,
}: {
  collectionId: string
  collectionName: string
  initialFile?: StorageFile | null
  saving: boolean
  error?: string
  onClearError: () => void
  onAccessLost: (error: Error) => void
  onCreate: (input: StorageShareCreateInput) => void
  onClose: () => void
}) {
  const { t } = useTranslation()
  const id = useId()
  const formId = `${id}-form`
  const nameInput = useRef<HTMLInputElement>(null)
  const [name, setName] = useState(initialFile?.name ?? collectionName)
  const [scope, setScope] = useState<StorageShareScope>(initialFile ? 'file' : 'collection')
  const [fileId, setFileId] = useState(initialFile?.id ?? '')
  const [expiry, setExpiry] = useState<ExpiryChoice>('never')
  const [files, setFiles] = useState<StorageFile[]>(() => (initialFile ? [initialFile] : []))
  const [loadingFiles, setLoadingFiles] = useState(false)

  useEffect(() => {
    nameInput.current?.focus()
    nameInput.current?.select()
  }, [])

  useEffect(() => {
    if (scope !== 'file' || initialFile) return
    const controller = new AbortController()
    setLoadingFiles(true)
    void api<StoragePage<StorageFile>>(`${collectionUrl(collectionId)}/files?limit=100`, { signal: controller.signal })
      .then(page => {
        if (controller.signal.aborted) return
        setFiles(page.items)
        setFileId(current => (current && page.items.some(item => item.id === current) ? current : page.items[0]?.id ?? ''))
      })
      .catch((failure: Error) => {
        if (controller.signal.aborted) return
        if (storageAccessLost(failure)) onAccessLost(failure)
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoadingFiles(false)
      })
    return () => controller.abort()
  }, [collectionId, initialFile, onAccessLost, scope])

  const trimmed = name.trim()
  const valid = Boolean(trimmed) && (scope === 'collection' || Boolean(fileId))

  function submit(event: FormEvent) {
    event.preventDefault()
    if (!valid || saving) return
    onClearError()
    onCreate({
      name: trimmed,
      file_id: scope === 'file' ? fileId : null,
      expires_in_hours: expiryHours(expiry),
    })
  }

  return <>
    <DialogHeader>
      <DialogTitle>{t('storage.share.create')}</DialogTitle>
      <DialogDescription>{t('storage.share.createHelp')}</DialogDescription>
    </DialogHeader>
    <DialogBody>
      <form id={formId} className="grid gap-4" onSubmit={submit}>
        <div className="grid gap-1.5">
          <Label htmlFor={`${id}-name`}>{t('storage.share.name')}</Label>
          <Input
            id={`${id}-name`}
            ref={nameInput}
            value={name}
            maxLength={120}
            required
            disabled={saving}
            onChange={event => {
              onClearError()
              setName(event.target.value)
            }}
          />
        </div>

        <div className="grid gap-1.5">
          <Label htmlFor={`${id}-scope`}>{t('storage.share.scopeLabel')}</Label>
          <Select
            value={scope}
            disabled={saving}
            onValueChange={next => {
              onClearError()
              setScope(next as StorageShareScope)
            }}
          >
            <SelectTrigger id={`${id}-scope`} className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="collection">{t('storage.share.scopeCollection')}</SelectItem>
              <SelectItem value="file">{t('storage.share.scopeFile')}</SelectItem>
            </SelectContent>
          </Select>
        </div>

        {scope === 'file' && <div className="grid gap-1.5">
          <Label htmlFor={`${id}-file`}>{t('storage.share.fileLabel')}</Label>
          <Select
            value={fileId}
            disabled={saving || loadingFiles || files.length === 0}
            onValueChange={value => {
              onClearError()
              setFileId(value)
            }}
          >
            <SelectTrigger id={`${id}-file`} className="w-full">
              <SelectValue placeholder={t(loadingFiles ? 'common.loading' : 'storage.share.chooseFile')} />
            </SelectTrigger>
            <SelectContent emptyMessage={t('storage.share.noFilesToShare')}>
              {files.map(file => (
                <SelectItem key={file.id} value={file.id}>{file.name}</SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>}

        <div className="grid gap-1.5">
          <Label htmlFor={`${id}-expiry`}>{t('storage.share.expiryLabel')}</Label>
          <Select
            value={expiry}
            disabled={saving}
            onValueChange={next => {
              onClearError()
              setExpiry(next as ExpiryChoice)
            }}
          >
            <SelectTrigger id={`${id}-expiry`} className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="never">{t('storage.share.expiryNever')}</SelectItem>
              <SelectItem value="24">{t('storage.share.expiry24h')}</SelectItem>
              <SelectItem value="168">{t('storage.share.expiry7d')}</SelectItem>
              <SelectItem value="720">{t('storage.share.expiry30d')}</SelectItem>
              <SelectItem value="2160">{t('storage.share.expiry90d')}</SelectItem>
            </SelectContent>
          </Select>
        </div>

        {error && <Alert variant="destructive"><TriangleAlert /><AlertDescription>{error}</AlertDescription></Alert>}
      </form>
    </DialogBody>
    <DialogFooter>
      <Button type="button" variant="outline" disabled={saving} onClick={onClose}>{t('common.cancel')}</Button>
      <Button type="submit" form={formId} disabled={saving || !valid}><Link2 />{t('storage.share.create')}</Button>
    </DialogFooter>
  </>
}

export function StorageShareRotateDialog({
  share,
  saving,
  error,
  onConfirm,
  onClose,
}: {
  share: StorageShare
  saving: boolean
  error?: string
  onConfirm: () => void
  onClose: () => void
}) {
  const { t } = useTranslation()
  return <>
    <DialogHeader>
      <DialogTitle>{t('storage.share.rotate')}</DialogTitle>
      <DialogDescription>{t('storage.share.rotateHelp', { name: share.name })}</DialogDescription>
    </DialogHeader>
    {error && <DialogBody>
      <Alert variant="destructive"><TriangleAlert /><AlertDescription>{error}</AlertDescription></Alert>
    </DialogBody>}
    <DialogFooter>
      <Button type="button" variant="outline" disabled={saving} onClick={onClose}>{t('common.cancel')}</Button>
      <Button type="button" disabled={saving} onClick={onConfirm}><RotateCw />{t('storage.share.rotate')}</Button>
    </DialogFooter>
  </>
}

export function StorageShareLinkDialog({ url, rotated }: { url: string; rotated: boolean }) {
  const { t } = useTranslation()
  const id = useId()
  const focusLink = useCallback((input: HTMLInputElement | null) => {
    input?.focus()
    input?.select()
  }, [])
  const [status, setStatus] = useState<'copied' | 'failed'>()

  return <>
    <DialogHeader>
      <DialogTitle>{t('storage.share.link')}</DialogTitle>
      <DialogDescription>{t(rotated ? 'storage.share.rotated' : 'storage.share.linkOnce')}</DialogDescription>
    </DialogHeader>
    <DialogBody className="space-y-2">
      <Label htmlFor={id}>{t('storage.share.link')}</Label>
      <div className="flex items-center gap-2">
        <Input id={id} value={url} readOnly className="min-w-0 font-mono text-xs" ref={focusLink} />
        <Button
          type="button"
          variant="outline"
          size="icon"
          aria-label={t('storage.share.copy')}
          onClick={async () => {
            try {
              await navigator.clipboard.writeText(url)
              setStatus('copied')
            } catch {
              setStatus('failed')
            }
          }}
        >
          {status === 'copied' ? <Check /> : <Copy />}
        </Button>
      </div>
      {status === 'copied' && <p role="status" className="text-sm text-muted-foreground">{t('storage.share.copied')}</p>}
      {status === 'failed' && <Alert variant="destructive"><TriangleAlert /><AlertDescription>
        {t('storage.share.copyFailed')}
      </AlertDescription></Alert>}
    </DialogBody>
    <DialogFooter showCloseButton />
  </>
}
