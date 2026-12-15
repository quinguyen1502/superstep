import { useCallback, useEffect, useEffectEvent, useMemo, useState } from 'react'
import { Check, Copy, Download, Loader2, RotateCcw } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Dialog, DialogBody, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from '@/components/ui/empty'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { api, ApiError } from '@/lib/api'
import { fmtDate } from '@/lib/i18n'
import { fileSize, fileUrl, storageAccessLost, type StorageFile } from '@/lib/storage'
import { fileExtension, StorageFileIcon } from './storage-file-icon'

export type PreviewMode = 'csv' | 'tsv' | 'json' | 'text' | 'image' | 'pdf' | 'audio' | 'video' | 'unsupported'

const MAX_TEXT_PREVIEW_BYTES = 256 * 1024
const MAX_TEXT_FETCH_BYTES = 5 * 1024 * 1024
const MAX_MEDIA_FETCH_BYTES = 15 * 1024 * 1024
const DEFAULT_MAX_CSV_ROWS = 200

const TEXT_EXT = new Set([
  'txt', 'md', 'markdown', 'log', 'yaml', 'yml', 'xml', 'html', 'htm',
  'js', 'mjs', 'cjs', 'ts', 'tsx', 'jsx', 'py', 'css', 'scss', 'sql',
  'sh', 'bash', 'toml', 'ini', 'env', 'go', 'rs', 'java', 'c', 'cpp', 'h', 'rtf',
])
const IMAGE_EXT = new Set(['png', 'jpg', 'jpeg', 'webp', 'gif', 'svg', 'avif', 'bmp', 'ico'])
const AUDIO_EXT = new Set(['mp3', 'wav', 'ogg', 'm4a', 'flac', 'aac'])
const VIDEO_EXT = new Set(['mp4', 'webm', 'mov', 'mkv', 'avi'])

const IMAGE_MIME_BY_EXT: Record<string, string> = {
  png: 'image/png',
  jpg: 'image/jpeg',
  jpeg: 'image/jpeg',
  webp: 'image/webp',
  gif: 'image/gif',
  svg: 'image/svg+xml',
  avif: 'image/avif',
  bmp: 'image/bmp',
  ico: 'image/x-icon',
}

export function previewMode(name: string, contentType: string): PreviewMode {
  const ext = fileExtension(name)
  const mime = contentType.split(';')[0].trim().toLowerCase()
  if (ext === 'csv' || mime === 'text/csv' || mime === 'application/csv') return 'csv'
  if (ext === 'tsv' || mime === 'text/tab-separated-values') return 'tsv'
  if (ext === 'json' || mime === 'application/json') return 'json'
  if (ext === 'pdf' || mime === 'application/pdf') return 'pdf'
  if (IMAGE_EXT.has(ext) || mime.startsWith('image/')) return 'image'
  if (AUDIO_EXT.has(ext) || mime.startsWith('audio/')) return 'audio'
  if (VIDEO_EXT.has(ext) || mime.startsWith('video/')) return 'video'
  if (TEXT_EXT.has(ext) || mime.startsWith('text/') || mime === 'application/xml' || mime === 'application/yaml' || mime === 'text/yaml' || mime === 'application/javascript') {
    return 'text'
  }
  return 'unsupported'
}

export function parseDelimited(text: string, delimiter: ',' | '\t', maxRows = DEFAULT_MAX_CSV_ROWS): {
  rows: string[][]
  truncatedRows: boolean
} {
  const rows: string[][] = []
  let row: string[] = []
  let field = ''
  let inQuotes = false
  let truncatedRows = false

  for (let i = 0; i < text.length; i += 1) {
    const ch = text[i]
    if (inQuotes) {
      if (ch === '"') {
        if (text[i + 1] === '"') {
          field += '"'
          i += 1
        } else {
          inQuotes = false
        }
      } else {
        field += ch
      }
      continue
    }

    if (ch === '"') {
      inQuotes = true
    } else if (ch === delimiter) {
      row.push(field)
      field = ''
    } else if (ch === '\r' || ch === '\n') {
      if (ch === '\r' && text[i + 1] === '\n') i += 1
      row.push(field)
      rows.push(row)
      row = []
      field = ''
      if (rows.length >= maxRows) {
        if (i < text.length - 1) truncatedRows = true
        break
      }
    } else {
      field += ch
    }
  }

  if (!truncatedRows && (field.length > 0 || row.length > 0)) {
    row.push(field)
    if (rows.length < maxRows) rows.push(row)
    else truncatedRows = true
  }

  while (rows.length > 1 && rows[rows.length - 1].length === 1 && rows[rows.length - 1][0] === '') {
    rows.pop()
  }

  return { rows, truncatedRows }
}

function resolveBlobType(file: StorageFile, mode: PreviewMode, fetchedType: string): string {
  if (mode === 'pdf') return 'application/pdf'
  if (fetchedType && fetchedType !== 'application/octet-stream') return fetchedType
  if (mode === 'image') {
    return IMAGE_MIME_BY_EXT[fileExtension(file.name)] ?? file.content_type
  }
  return file.content_type || fetchedType
}

type LoadedPreview =
  | { kind: 'text'; text: string; truncatedBytes: boolean }
  | { kind: 'media'; blob: Blob }

export function StorageFilePreviewDialog({ collectionId, file, downloading, loadBlob, onClose, onDownload, onAccessLost, onMissing }: {
  collectionId?: string
  file: StorageFile
  downloading: boolean
  loadBlob?: (signal: AbortSignal) => Promise<Blob>
  onClose: () => void
  onDownload: (file: StorageFile) => void
  onAccessLost?: (error: Error) => void
  onMissing?: (message: string) => void
}) {
  const { t, i18n } = useTranslation()
  const mode = previewMode(file.name, file.content_type)
  const isTextMode = mode === 'csv' || mode === 'tsv' || mode === 'json' || mode === 'text'
  const fetchLimit = isTextMode ? MAX_TEXT_FETCH_BYTES : MAX_MEDIA_FETCH_BYTES
  const tooLarge = mode !== 'unsupported' && file.size > fetchLimit

  const [revision, setRevision] = useState(0)
  const [loading, setLoading] = useState(mode !== 'unsupported' && !tooLarge)
  const [error, setError] = useState('')
  const [loaded, setLoaded] = useState<LoadedPreview | null>(null)
  const [objectUrl, setObjectUrl] = useState<string | null>(null)
  const [csvView, setCsvView] = useState<'table' | 'raw'>('table')
  const [copied, setCopied] = useState(false)

  const reload = useCallback(() => {
    setError('')
    setLoaded(null)
    setLoading(true)
    setRevision(value => value + 1)
  }, [])

  const handleAccessLost = useEffectEvent((failure: Error) => {
    onAccessLost?.(failure)
    onClose()
  })

  const handleMissing = useEffectEvent((message: string) => {
    onMissing?.(message)
    onClose()
  })

  useEffect(() => {
    if (mode === 'unsupported' || tooLarge) {
      setLoading(false)
      setLoaded(null)
      setError('')
      return
    }
    const controller = new AbortController()
    setLoading(true)
    setError('')
    setLoaded(null)

    const request = loadBlob
      ? loadBlob(controller.signal)
      : api<Blob>(`${fileUrl(collectionId ?? '', file.id)}/download`, {
          response: 'blob',
          signal: controller.signal,
        })

    void request.then(async blob => {
      if (controller.signal.aborted) return
      if (isTextMode) {
        const sliced = blob.slice(0, MAX_TEXT_PREVIEW_BYTES)
        const buffer = await sliced.arrayBuffer()
        if (controller.signal.aborted) return
        const decoded = new TextDecoder('utf-8', { fatal: false }).decode(buffer)
        setLoaded({ kind: 'text', text: decoded, truncatedBytes: blob.size > MAX_TEXT_PREVIEW_BYTES })
      } else {
        const type = resolveBlobType(file, mode, blob.type)
        const typedBlob = type && blob.type !== type ? new Blob([blob], { type }) : blob
        setLoaded({ kind: 'media', blob: typedBlob })
      }
    }).catch((failure: Error) => {
      if (controller.signal.aborted) return
      if (storageAccessLost(failure) || (failure instanceof ApiError && failure.code === 'STORAGE_SHARE_NOT_FOUND')) {
        handleAccessLost(failure)
        return
      }
      if (failure instanceof ApiError && failure.code === 'STORAGE_FILE_NOT_FOUND') {
        handleMissing(failure.message)
        return
      }
      setError(failure.message || t('errors.INTERNAL_ERROR'))
    }).finally(() => {
      if (!controller.signal.aborted) setLoading(false)
    })

    return () => controller.abort()
  }, [collectionId, file, isTextMode, loadBlob, mode, tooLarge, revision, t])

  useEffect(() => {
    if (loaded?.kind !== 'media') {
      setObjectUrl(null)
      return
    }
    const url = URL.createObjectURL(loaded.blob)
    setObjectUrl(url)
    return () => URL.revokeObjectURL(url)
  }, [loaded])

  const parsedTable = useMemo(() => {
    if (loaded?.kind !== 'text' || (mode !== 'csv' && mode !== 'tsv')) return null
    return parseDelimited(loaded.text, mode === 'tsv' ? '\t' : ',', DEFAULT_MAX_CSV_ROWS)
  }, [loaded, mode])

  const formattedText = useMemo(() => {
    if (loaded?.kind !== 'text') return ''
    if (mode !== 'json' || loaded.truncatedBytes) return loaded.text
    try {
      return JSON.stringify(JSON.parse(loaded.text), null, 2)
    } catch {
      return loaded.text
    }
  }, [loaded, mode])

  async function copyText() {
    if (!formattedText || !navigator.clipboard) return
    try {
      await navigator.clipboard.writeText(formattedText)
      setCopied(true)
      window.setTimeout(() => setCopied(false), 1800)
    } catch {
      // Clipboard may be unavailable in restricted contexts; ignore silently.
    }
  }

  return <Dialog open onOpenChange={open => { if (!open) onClose() }}>
    <DialogContent className="flex max-h-[calc(100dvh-2rem)] flex-col sm:max-w-3xl">
      <DialogHeader>
        <div className="flex items-start gap-3">
          <StorageFileIcon name={file.name} contentType={file.content_type} size="lg" />
          <div className="min-w-0 space-y-1">
            <DialogTitle className="wrap-anywhere">{file.name}</DialogTitle>
            <DialogDescription className="wrap-anywhere">
              {file.content_type} · {fileSize(file.size, i18n.language)} · {fmtDate(file.created)}
            </DialogDescription>
          </div>
        </div>
      </DialogHeader>

      <DialogBody className="space-y-3">
        {loading && <div role="status" className="space-y-2 py-2">
          <span className="sr-only">{t('common.loading')}</span>
          <Skeleton className="h-6 w-48" />
          <Skeleton className="h-56 w-full" />
        </div>}

        {!loading && error && <Alert variant="destructive">
          <AlertDescription className="flex flex-wrap items-center justify-between gap-2">
            <span>{error}</span>
            <Button type="button" size="sm" variant="outline" onClick={reload}>
              <RotateCcw />{t('common.retry')}
            </Button>
          </AlertDescription>
        </Alert>}

        {!loading && !error && (mode === 'unsupported' || tooLarge) && <Empty className="border border-dashed">
          <EmptyHeader>
            <EmptyMedia><StorageFileIcon name={file.name} contentType={file.content_type} size="lg" /></EmptyMedia>
            <EmptyTitle>{t(tooLarge ? 'storage.previewTooLarge' : 'storage.previewUnsupported')}</EmptyTitle>
            <EmptyDescription>{t('storage.previewUnsupportedHint')}</EmptyDescription>
          </EmptyHeader>
        </Empty>}

        {!loading && !error && loaded?.kind === 'text' && <>
          <div className="flex flex-wrap items-center justify-between gap-2">
            {(mode === 'csv' || mode === 'tsv') ? <div role="group" aria-label={t('storage.viewMode')} className="flex items-center gap-1">
              <Button type="button" size="sm" variant={csvView === 'table' ? 'secondary' : 'outline'}
                aria-pressed={csvView === 'table'} onClick={() => setCsvView('table')}>
                {t('storage.previewTable')}
              </Button>
              <Button type="button" size="sm" variant={csvView === 'raw' ? 'secondary' : 'outline'}
                aria-pressed={csvView === 'raw'} onClick={() => setCsvView('raw')}>
                {t('storage.previewRaw')}
              </Button>
            </div> : <span />}
            <Button type="button" size="sm" variant="outline" onClick={() => void copyText()}>
              {copied ? <Check /> : <Copy />}
              {t(copied ? 'storage.copied' : 'storage.copyContent')}
            </Button>
          </div>

          {loaded.truncatedBytes && <Alert>
            <AlertDescription>{t('storage.previewTruncated', { limit: fileSize(MAX_TEXT_PREVIEW_BYTES, i18n.language) })}</AlertDescription>
          </Alert>}

          {parsedTable && csvView === 'table' ? <>
            {parsedTable.truncatedRows && <Alert>
              <AlertDescription>{t('storage.previewRowsTruncated', { count: DEFAULT_MAX_CSV_ROWS })}</AlertDescription>
            </Alert>}
            <div className="overflow-auto rounded-lg border">
              <Table>
                {parsedTable.rows[0] && <TableHeader>
                  <TableRow>
                    {parsedTable.rows[0].map((cell, columnIndex) => (
                      <TableHead key={columnIndex}>{cell}</TableHead>
                    ))}
                  </TableRow>
                </TableHeader>}
                <TableBody>
                  {parsedTable.rows.slice(1).map((row, rowIndex) => (
                    <TableRow key={rowIndex}>
                      {(parsedTable.rows[0] ?? row).map((_, columnIndex) => (
                        <TableCell key={columnIndex} className="whitespace-pre-wrap wrap-anywhere">
                          {row[columnIndex] ?? ''}
                        </TableCell>
                      ))}
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </> : <pre className="overflow-x-auto rounded-lg border bg-muted/40 p-3 font-mono text-xs leading-relaxed whitespace-pre-wrap wrap-anywhere">
            {formattedText}
          </pre>}
        </>}

        {!loading && !error && loaded?.kind === 'media' && objectUrl && <>
          {mode === 'image' && <div className="flex items-center justify-center rounded-lg border bg-muted/30 p-3">
            <img src={objectUrl} alt={file.name} className="max-h-[60vh] max-w-full rounded-md object-contain" />
          </div>}
          {mode === 'pdf' && <iframe src={objectUrl} title={file.name} className="h-[65vh] w-full rounded-lg border bg-background" />}
          {mode === 'audio' && <div className="rounded-lg border bg-muted/30 p-4">
            <audio controls src={objectUrl} className="w-full" />
          </div>}
          {mode === 'video' && <div className="overflow-hidden rounded-lg border bg-muted/30 p-2">
            <video controls src={objectUrl} className="max-h-[60vh] w-full rounded-md" />
          </div>}
        </>}
      </DialogBody>

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>{t('common.close')}</Button>
        <Button type="button" disabled={downloading} onClick={() => onDownload(file)}>
          {downloading ? <Loader2 className="animate-spin" /> : <Download />}
          {t('storage.download')}
        </Button>
      </DialogFooter>
    </DialogContent>
  </Dialog>
}
