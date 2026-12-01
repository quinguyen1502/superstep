import { useEffect, useId, useRef, useState } from 'react'
import { CloudUpload, Loader2, RotateCcw, X } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Dialog, DialogBody, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { api } from '@/lib/api'
import { fileSize, storageAccessLost } from '@/lib/storage'
import { cn } from '@/lib/utils'

type Upload = { file: File; key: string }

export function StorageUpload({ url, maxBytes, onUploaded, onAccessLost, onBusyChange }: {
  url: string
  maxBytes: number
  onUploaded: (name: string) => void
  onAccessLost: (error: Error) => void
  onBusyChange?: (busy: boolean) => void
}) {
  const { t, i18n } = useTranslation()
  const limitHint = useId()
  const [dragging, setDragging] = useState(false)
  const [progress, setProgress] = useState<{ name: string; percent: number } | null>(null)
  const [failed, setFailed] = useState<{ upload?: Upload; message: string } | null>(null)
  const [notice, setNotice] = useState('')
  const inFlight = useRef<AbortController | null>(null)
  useEffect(() => () => inFlight.current?.abort(), [])

  async function uploadFile(upload: Upload) {
    if (inFlight.current) return
    const { file, key } = upload
    setFailed(null)
    setNotice('')
    if (file.size > maxBytes) {
      setFailed({ message: t('storage.fileTooLarge', { limit: fileSize(maxBytes, i18n.language) }) })
      return
    }
    const controller = new AbortController()
    inFlight.current = controller
    onBusyChange?.(true)
    setProgress({ name: file.name, percent: 0 })
    try {
      await api(url, {
        method: 'POST',
        body: file,
        signal: controller.signal,
        headers: {
          'Content-Type': file.type || 'application/octet-stream',
          'X-File-Name': encodeURIComponent(file.name),
          'Idempotency-Key': key,
        },
        onUploadProgress: percent => {
          if (!controller.signal.aborted) setProgress({ name: file.name, percent })
        },
      })
      if (!controller.signal.aborted) {
        setNotice(t('storage.uploaded', { name: file.name }))
        onUploaded(file.name)
      }
    } catch (error) {
      if (controller.signal.aborted) return
      if (error instanceof Error && storageAccessLost(error)) {
        onAccessLost(error)
        return
      }
      setFailed({ upload, message: error instanceof Error ? error.message : t('errors.INTERNAL_ERROR') })
    } finally {
      if (inFlight.current === controller) {
        inFlight.current = null
        if (!controller.signal.aborted) {
          setProgress(null)
          onBusyChange?.(false)
        }
      }
    }
  }

  function choose(files: FileList | null) {
    if (!files?.length || inFlight.current) return
    if (files.length !== 1) {
      setFailed({ message: t('storage.oneFile') })
      setNotice('')
      return
    }
    void uploadFile({ file: files[0], key: Array.from(crypto.getRandomValues(new Uint8Array(16)), byte => byte.toString(16).padStart(2, '0')).join('') })
  }

  return <div className="space-y-3">
    <div className={cn('relative grid justify-items-center gap-1.5 rounded-lg border border-dashed px-4 py-8 text-center focus-within:ring-2 focus-within:ring-ring',
      dragging ? 'border-primary bg-accent' : 'bg-muted/30')}
      onDragOver={event => {
        if (!event.dataTransfer.types.includes('Files')) return
        event.preventDefault()
        event.dataTransfer.dropEffect = progress ? 'none' : 'copy'
        setDragging(!progress)
      }}
      onDragLeave={event => {
        if (!(event.relatedTarget instanceof Node) || !event.currentTarget.contains(event.relatedTarget)) setDragging(false)
      }}
      onDrop={event => {
        event.preventDefault()
        setDragging(false)
        choose(event.dataTransfer.files)
      }}>
      <CloudUpload aria-hidden="true" className="size-6 text-muted-foreground" />
      <span className="text-sm font-medium">{t('storage.dropFile')}</span>
      <span id={limitHint} className="text-xs text-muted-foreground">{t('storage.uploadLimit', { limit: fileSize(maxBytes, i18n.language) })}</span>
      <Input type="file" aria-label={t('storage.uploadFile')} aria-describedby={limitHint} className="absolute inset-0 size-full cursor-pointer opacity-0 disabled:opacity-0"
        disabled={!!progress} onChange={event => { choose(event.currentTarget.files); event.currentTarget.value = '' }} />
    </div>
    {progress && <div className="flex items-center gap-2 rounded-lg border p-3 text-sm" role="status">
      <Loader2 aria-hidden="true" className="size-4 shrink-0 animate-spin text-muted-foreground" />
      <span className="min-w-0 flex-1 wrap-anywhere">{progress.percent === 100
        ? t('storage.processing', { name: progress.name })
        : t('storage.uploading', { name: progress.name, percent: progress.percent })}</span>
    </div>}
    {notice && <p role="status" className="wrap-anywhere text-sm text-success">{notice}</p>}
    {failed && <Alert variant="destructive">
      <AlertDescription className="wrap-anywhere">
        {failed.upload && <span className="font-medium">{failed.upload.file.name}</span>}
        <span>{failed.message}</span>
        <div className="flex flex-wrap items-center gap-2">
          {failed.upload && <Button size="sm" variant="outline" onClick={() => void uploadFile(failed.upload!)}><RotateCcw />{t('common.retry')}</Button>}
          <Button size="sm" variant="ghost" onClick={() => setFailed(null)}><X />{t('storage.dismiss')}</Button>
        </div>
      </AlertDescription>
    </Alert>}
  </div>
}

export function StorageUploadDialog({ collectionName, url, maxBytes, onClose, onUploaded, onAccessLost }: {
  collectionName: string
  url: string
  maxBytes: number
  onClose: () => void
  onUploaded: (name: string) => void
  onAccessLost: (error: Error) => void
}) {
  const { t } = useTranslation()
  const [busy, setBusy] = useState(false)

  return <Dialog open onOpenChange={open => { if (!open && !busy) onClose() }}>
    <DialogContent showCloseButton={!busy} className="flex max-h-[calc(100dvh-2rem)] flex-col sm:max-w-md">
      <DialogHeader>
        <DialogTitle>{t('storage.uploadFile')}</DialogTitle>
        <DialogDescription>{t('storage.uploadDialogDescription', { name: collectionName })}</DialogDescription>
      </DialogHeader>
      <DialogBody>
        <StorageUpload
          url={url}
          maxBytes={maxBytes}
          onBusyChange={setBusy}
          onAccessLost={error => {
            setBusy(false)
            onAccessLost(error)
          }}
          onUploaded={name => {
            onUploaded(name)
            onClose()
          }}
        />
      </DialogBody>
      <DialogFooter>
        <Button type="button" variant="outline" disabled={busy} onClick={onClose}>{t('common.close')}</Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
}
