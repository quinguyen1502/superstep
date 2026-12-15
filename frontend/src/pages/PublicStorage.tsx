import { useCallback, useEffect, useRef, useState } from 'react'
import { Download, Eye, FolderOpen, Loader2, Search, SearchX, TriangleAlert } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { useLocation } from 'react-router-dom'
import { LanguageSwitcher } from '@/components/language-switcher'
import { StorageFileIcon } from '@/components/storage/storage-file-icon'
import { StorageFilePreviewDialog } from '@/components/storage/storage-file-preview-dialog'
import { ThemeToggle } from '@/components/theme-toggle'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card, CardFooter, CardHeader, CardTitle } from '@/components/ui/card'
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from '@/components/ui/empty'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { api, ApiError } from '@/lib/api'
import { fmtDate } from '@/lib/i18n'
import { fileSize, saveBlobDownload, type StorageFile, type StoragePage } from '@/lib/storage'
import {
  publicStorageOptions,
  STORAGE_SHARE_API,
  STORAGE_SHARE_PAGE_SIZE,
  storageShareToken,
  type PublicStorageFiles,
  type PublicStorageView,
} from '@/lib/storage-shares'
import { useSystemTheme } from '@/lib/theme'

type FileResult = { search: string; page: StoragePage<StorageFile> }

function isShareUnavailable(error: unknown): boolean {
  return error instanceof ApiError && (error.code === 'STORAGE_SHARE_NOT_FOUND' || error.code === 'STORAGE_DISABLED')
}

function PublicStorageReader({ token }: { token: string }) {
  const { t, i18n } = useTranslation()
  const [view, setView] = useState<PublicStorageView | null>(null)
  const [viewError, setViewError] = useState<unknown>(token ? null : new ApiError({ code: 'STORAGE_SHARE_NOT_FOUND' }, 404))
  const [viewRevision, setViewRevision] = useState(0)
  const [query, setQuery] = useState('')
  const [offset, setOffset] = useState(0)
  const [filesRevision, setFilesRevision] = useState(0)
  const [result, setResult] = useState<FileResult | null>(null)
  const [fileError, setFileError] = useState('')
  const [actionError, setActionError] = useState('')
  const [downloading, setDownloading] = useState<string | null>(null)
  const [previewFile, setPreviewFile] = useState<StorageFile | null>(null)
  const downloadRequest = useRef<AbortController | null>(null)
  const search = query.trim()
  const files = result?.search === search ? result.page : null

  useEffect(() => () => {
    downloadRequest.current?.abort()
  }, [])

  useEffect(() => {
    if (!token) {
      setView(null)
      setViewError(new ApiError({ code: 'STORAGE_SHARE_NOT_FOUND' }, 404))
      return
    }
    const controller = new AbortController()
    setViewError(null)
    void api<PublicStorageView>(STORAGE_SHARE_API, publicStorageOptions(token, controller.signal))
      .then(data => {
        if (!controller.signal.aborted) setView(data)
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        setView(null)
        setViewError(error)
      })
    return () => controller.abort()
  }, [token, viewRevision])

  const isCollection = view?.scope === 'collection'
  useEffect(() => {
    if (!token || !isCollection) return
    const controller = new AbortController()
    setFileError('')
    const params = new URLSearchParams({
      limit: String(STORAGE_SHARE_PAGE_SIZE),
      offset: String(offset),
    })
    if (search) params.set('q', search)
    void api<PublicStorageFiles>(`${STORAGE_SHARE_API}/files?${params}`, publicStorageOptions(token, controller.signal))
      .then(page => {
        if (controller.signal.aborted) return
        setResult(previous => ({
          search,
          page: {
            ...page,
            items:
              offset && previous?.search === search
                ? [...previous.page.items, ...page.items.filter(item => !previous.page.items.some(file => file.id === item.id))]
                : page.items,
          },
        }))
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        if (isShareUnavailable(error)) {
          setView(null)
          setViewError(error)
          return
        }
        setFileError(error instanceof Error ? error.message : t('errors.INTERNAL_ERROR'))
      })
    return () => controller.abort()
  }, [filesRevision, isCollection, offset, search, t, token])

  const fileDownloadUrl = useCallback(
    (fileId: string) =>
      view?.scope === 'file'
        ? `${STORAGE_SHARE_API}/download`
        : `${STORAGE_SHARE_API}/files/${encodeURIComponent(fileId)}/download`,
    [view?.scope],
  )

  const loadPreviewBlob = useCallback(
    (signal: AbortSignal) => {
      if (!token || !previewFile) return Promise.reject(new ApiError({ code: 'STORAGE_SHARE_NOT_FOUND' }, 404))
      return api<Blob>(fileDownloadUrl(previewFile.id), {
        ...publicStorageOptions(token, signal),
        response: 'blob',
      })
    },
    [fileDownloadUrl, previewFile, token],
  )

  async function download(file: StorageFile) {
    if (!token || downloadRequest.current) return
    const controller = new AbortController()
    downloadRequest.current = controller
    setDownloading(file.id)
    setActionError('')
    try {
      const blob = await api<Blob>(fileDownloadUrl(file.id), {
        ...publicStorageOptions(token, controller.signal),
        response: 'blob',
      })
      if (controller.signal.aborted) return
      saveBlobDownload(blob, file.name)
    } catch (error) {
      if (controller.signal.aborted) return
      if (isShareUnavailable(error)) {
        setPreviewFile(null)
        setView(null)
        setViewError(error)
        return
      }
      if (error instanceof ApiError && error.code === 'STORAGE_FILE_NOT_FOUND') {
        setResult(null)
        setFilesRevision(previous => previous + 1)
      }
      setActionError(error instanceof Error ? error.message : t('errors.INTERNAL_ERROR'))
    } finally {
      if (downloadRequest.current === controller) {
        downloadRequest.current = null
        if (!controller.signal.aborted) setDownloading(null)
      }
    }
  }

  if (viewError) {
    if (isShareUnavailable(viewError)) {
      return <Empty className="border border-dashed">
        <EmptyHeader>
          <EmptyMedia variant="icon"><FolderOpen /></EmptyMedia>
          <EmptyTitle>{t('storage.share.unavailable')}</EmptyTitle>
          <EmptyDescription>{t('storage.share.unavailableHelp')}</EmptyDescription>
        </EmptyHeader>
      </Empty>
    }
    return <Alert variant="destructive">
      <TriangleAlert />
      <AlertDescription className="flex flex-wrap items-center justify-between gap-2">
        <span>{viewError instanceof Error ? viewError.message : t('errors.INTERNAL_ERROR')}</span>
        <Button type="button" variant="outline" onClick={() => setViewRevision(previous => previous + 1)}>{t('common.retry')}</Button>
      </AlertDescription>
    </Alert>
  }

  if (!view) {
    return <div role="status" className="space-y-3">
      <span className="sr-only">{t('common.loading')}</span>
      <Skeleton className="h-8 w-56" />
      <Skeleton className="h-32 w-full" />
    </div>
  }

  const size = (bytes: number) => fileSize(bytes, i18n.language)

  return <div className="space-y-4">
    <div className="space-y-1">
      <h1 className="text-2xl font-semibold tracking-tight wrap-anywhere">{view.name}</h1>
      {view.expires_at != null && (
        <p className="text-xs text-muted-foreground">{t('storage.share.expiresOn', { date: fmtDate(view.expires_at) })}</p>
      )}
    </div>

    {actionError && <Alert variant="destructive"><TriangleAlert /><AlertDescription>{actionError}</AlertDescription></Alert>}

    {view.scope === 'file' && view.file && <Card className="max-w-xl">
      <CardHeader className="flex-row items-center gap-3 space-y-0">
        <StorageFileIcon name={view.file.name} contentType={view.file.content_type} size="lg" />
        <div className="min-w-0 space-y-1">
          <CardTitle className="wrap-anywhere">{view.file.name}</CardTitle>
          <p className="text-xs wrap-anywhere text-muted-foreground">
            {view.file.content_type} · {size(view.file.size)} · {fmtDate(view.file.created)}
          </p>
        </div>
      </CardHeader>
      <CardFooter className="flex flex-wrap gap-2">
        <Button type="button" variant="outline" onClick={() => setPreviewFile(view.file)}>
          <Eye />{t('storage.share.previewFile')}
        </Button>
        <Button type="button" disabled={downloading !== null} onClick={() => { if (view.file) void download(view.file) }}>
          {downloading === view.file.id ? <Loader2 className="animate-spin" /> : <Download />}
          {t('storage.download')}
        </Button>
      </CardFooter>
    </Card>}

    {view.scope === 'collection' && <div className="space-y-4">
      <div className="relative min-w-0 sm:max-w-xs">
        <Search aria-hidden="true" className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input
          type="search"
          className="pl-8"
          aria-label={t('storage.search')}
          placeholder={t('storage.search')}
          value={query}
          maxLength={255}
          onChange={event => {
            setQuery(event.target.value)
            setOffset(0)
            setFileError('')
          }}
        />
      </div>

      {fileError && <Alert variant="destructive">
        <TriangleAlert />
        <AlertDescription className="flex flex-wrap items-center justify-between gap-2">
          <span>{fileError}</span>
          <Button type="button" variant="outline" onClick={() => { setFileError(''); setFilesRevision(previous => previous + 1) }}>
            {t('common.retry')}
          </Button>
        </AlertDescription>
      </Alert>}

      {!files && !fileError && <p role="status" className="text-sm text-muted-foreground">{t('common.loading')}</p>}

      {files && files.items.length === 0 && !fileError && <Empty className="border border-dashed">
        <EmptyHeader>
          <EmptyMedia variant="icon">{search ? <SearchX /> : <FolderOpen />}</EmptyMedia>
          <EmptyTitle>{t(search ? 'storage.noMatches' : 'storage.share.noFiles')}</EmptyTitle>
        </EmptyHeader>
      </Empty>}

      {Boolean(files?.items.length) && <div className="rounded-lg border">
        <Table className="table-fixed">
          <TableHeader><TableRow>
            <TableHead>{t('storage.fileName')}</TableHead>
            <TableHead className="hidden w-28 text-right sm:table-cell">{t('storage.fileSize')}</TableHead>
            <TableHead className="hidden w-52 lg:table-cell">{t('storage.uploadedAt')}</TableHead>
            <TableHead className="w-24 text-right"><span className="sr-only">{t('storage.actions')}</span></TableHead>
          </TableRow></TableHeader>
          <TableBody>{files?.items.map(file => <TableRow key={file.id}>
            <TableCell className="whitespace-normal">
              <div className="flex min-w-0 items-center gap-3">
                <StorageFileIcon name={file.name} contentType={file.content_type} />
                <div className="min-w-0">
                  <button
                    type="button"
                    onClick={() => setPreviewFile(file)}
                    className="max-w-full rounded-xs text-left font-medium wrap-anywhere hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none"
                  >
                    {file.name}
                  </button>
                  <div className="text-xs wrap-anywhere text-muted-foreground">
                    {file.content_type}<span className="sm:hidden"> · {size(file.size)}</span>
                  </div>
                </div>
              </div>
            </TableCell>
            <TableCell className="hidden text-right tabular-nums text-muted-foreground sm:table-cell">{size(file.size)}</TableCell>
            <TableCell className="hidden text-muted-foreground lg:table-cell">{fmtDate(file.created)}</TableCell>
            <TableCell>
              <div className="flex items-center justify-end gap-1">
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  aria-label={t('storage.previewNamed', { name: file.name })}
                  onClick={() => setPreviewFile(file)}
                >
                  <Eye />
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  aria-label={t('storage.downloadNamed', { name: file.name })}
                  disabled={downloading !== null}
                  onClick={() => void download(file)}
                >
                  {downloading === file.id ? <Loader2 className="animate-spin" /> : <Download />}
                </Button>
              </div>
            </TableCell>
          </TableRow>)}</TableBody>
        </Table>
      </div>}

      {files?.next_offset != null && <Button
        type="button"
        variant="outline"
        disabled={Boolean(offset && offset === files.next_offset)}
        onClick={() => { setFileError(''); setOffset(files.next_offset!) }}
      >
        {t('storage.moreFiles')}
      </Button>}
    </div>}

    {previewFile && <StorageFilePreviewDialog
      file={previewFile}
      downloading={downloading !== null}
      loadBlob={loadPreviewBlob}
      onClose={() => setPreviewFile(null)}
      onDownload={file => { void download(file) }}
      onAccessLost={error => {
        setView(null)
        setViewError(error)
      }}
      onMissing={message => {
        setResult(null)
        setActionError(message)
        setFilesRevision(previous => previous + 1)
      }}
    />}
  </div>
}

export function PublicStoragePage() {
  const { t } = useTranslation()
  const token = storageShareToken(useLocation().hash)
  useSystemTheme()

  return <div className="min-h-dvh bg-background text-foreground">
    <title>{t('storage.share.sharedStorage')}</title>
    <meta name="robots" content="noindex" />
    <meta name="referrer" content="no-referrer" />
    <header className="border-b">
      <div className="mx-auto flex h-14 max-w-7xl items-center justify-between gap-2 px-4 sm:px-6">
        <span className="flex items-center gap-2 text-sm font-medium">
          <FolderOpen className="size-4" aria-hidden="true" />
          {t('storage.share.readOnly')}
        </span>
        <div className="flex items-center gap-1"><LanguageSwitcher localOnly /><ThemeToggle /></div>
      </div>
    </header>
    <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
      <PublicStorageReader key={token} token={token} />
    </main>
  </div>
}
