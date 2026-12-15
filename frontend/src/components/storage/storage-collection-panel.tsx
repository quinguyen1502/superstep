import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { ArrowLeft, ChevronRight, Download, Eye, FolderOpen, Info, LayoutGrid, LayoutList, Link2, Loader2, MoreHorizontal, Search, SearchX, Trash2, Upload } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router-dom'
import { Tip } from '@/components/tip'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardAction, CardContent, CardFooter, CardHeader } from '@/components/ui/card'
import { DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuSeparator, DropdownMenuTrigger } from '@/components/ui/dropdown-menu'
import { Dialog, DialogContent } from '@/components/ui/dialog'
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from '@/components/ui/empty'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { useConfirmDelete } from '@/components/use-confirm-delete'
import { api, ApiError } from '@/lib/api'
import { fmtDate } from '@/lib/i18n'
import { type Team } from '@/lib/rbac'
import { collectionUrl, fileSize, fileUrl, saveBlobDownload, storageAccessLost, type StorageDetail, type StorageFile, type StoragePage } from '@/lib/storage'
import { collectionSharesUrl, storageShareUrl, type StorageShareCreated, type StorageShareCreateInput } from '@/lib/storage-shares'
import { cn } from '@/lib/utils'
import { StorageAccessPanel } from './storage-access-panel'
import { fileExtensionBadge, StorageFileIcon } from './storage-file-icon'
import { StorageFilePreviewDialog } from './storage-file-preview-dialog'
import { StorageShareCreateDialog, StorageShareLinkDialog } from './storage-share-dialogs'
import { StorageSharesPanel } from './storage-shares-panel'
import { StorageUploadDialog } from './storage-upload'

type FileResult = { search: string; page: StoragePage<StorageFile> }
type ViewMode = 'list' | 'grid'
type QuickShareDialog = { kind: 'create'; file: StorageFile } | { kind: 'link'; url: string }

const VIEW_KEY = 'studio-storage-view-mode'

export function StorageCollectionPanel({ id, teams, mobileDetail = false, tab = 'files', grantWorkflow, onTabChange, onCatalogChange }: {
  id: string
  teams: Team[] | null
  mobileDetail?: boolean
  tab?: 'files' | 'access' | 'shares'
  grantWorkflow?: string
  onTabChange?: (tab: 'files' | 'access' | 'shares') => void
  onCatalogChange: () => void
}) {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const confirm = useConfirmDelete('storage-delete')
  const [view, setView] = useState<ViewMode>(() => localStorage.getItem(VIEW_KEY) === 'grid' ? 'grid' : 'list')
  const [revision, setRevision] = useState(0)
  const [detail, setDetail] = useState<StorageDetail | null>(null)
  const [detailError, setDetailError] = useState('')
  const [query, setQuery] = useState('')
  const [offset, setOffset] = useState(0)
  const [result, setResult] = useState<FileResult | null>(null)
  const [fileError, setFileError] = useState('')
  const [actionError, setActionError] = useState('')
  const [uploadNotice, setUploadNotice] = useState('')
  const [uploadOpen, setUploadOpen] = useState(false)
  const [previewFile, setPreviewFile] = useState<StorageFile | null>(null)
  const [downloading, setDownloading] = useState<string | null>(null)
  const [quickShare, setQuickShare] = useState<QuickShareDialog | null>(null)
  const [shareSaving, setShareSaving] = useState(false)
  const [shareError, setShareError] = useState('')
  const [sharesRevision, setSharesRevision] = useState(0)
  const deleteRequest = useRef<AbortController | null>(null)
  const downloadRequest = useRef<AbortController | null>(null)
  const collectionRequest = useRef<AbortController | null>(null)
  const filesRequest = useRef<AbortController | null>(null)
  const url = collectionUrl(id)
  const search = query.trim()
  const files = result?.search === search ? result.page : null

  useEffect(() => () => {
    downloadRequest.current?.abort()
    deleteRequest.current?.abort()
  }, [])

  function changeView(next: ViewMode) {
    setView(next)
    localStorage.setItem(VIEW_KEY, next)
  }

  function refresh() {
    setOffset(0)
    setRevision(previous => previous + 1)
  }

  function clearAccess(error: Error) {
    collectionRequest.current?.abort()
    filesRequest.current?.abort()
    downloadRequest.current?.abort()
    deleteRequest.current?.abort()
    setDownloading(null)
    setUploadOpen(false)
    setPreviewFile(null)
    setQuickShare(null)
    setShareSaving(false)
    setShareError('')
    setUploadNotice('')
    setDetail(null)
    setResult(null)
    setQuery('')
    setOffset(0)
    setFileError('')
    setActionError('')
    setDetailError(error.message)
    confirm.close()
    onCatalogChange()
  }

  const onReadAccessLost = useEffectEvent(clearAccess)

  useEffect(() => {
    if (detailError) return
    const controller = new AbortController()
    collectionRequest.current = controller
    void api<StorageDetail>(url, { signal: controller.signal }).then(data => {
      if (!controller.signal.aborted) setDetail(data)
    }).catch((error: Error) => {
      if (controller.signal.aborted) return
      if (storageAccessLost(error)) { onReadAccessLost(error); return }
      setDetail(null)
      setResult(null)
      setDetailError(error.message)
    })
    return () => controller.abort()
  }, [url, revision, detailError])

  const canList = !!detail
  useEffect(() => {
    if (!canList || detailError) return
    const controller = new AbortController()
    filesRequest.current = controller
    const params = new URLSearchParams({ q: search, offset: String(offset) })
    void api<StoragePage<StorageFile>>(`${url}/files?${params}`, { signal: controller.signal }).then(page => {
      if (controller.signal.aborted) return
      setResult(previous => ({
        search,
        page: { ...page, items: offset && previous?.search === search
          ? [...previous.page.items, ...page.items.filter(item => !previous.page.items.some(file => file.id === item.id))]
          : page.items },
      }))
    }).catch((error: Error) => {
      if (controller.signal.aborted) return
      if (storageAccessLost(error)) { onReadAccessLost(error); return }
      setFileError(error.message)
    })
    return () => controller.abort()
  }, [canList, detailError, url, search, offset, revision])

  async function download(file: StorageFile) {
    if (downloadRequest.current) return
    const controller = new AbortController()
    downloadRequest.current = controller
    setDownloading(file.id)
    setActionError('')
    try {
      const blob = await api<Blob>(`${fileUrl(id, file.id)}/download`, { response: 'blob', signal: controller.signal })
      if (controller.signal.aborted) return
      saveBlobDownload(blob, file.name)
    } catch (error) {
      if (controller.signal.aborted) return
      if (error instanceof Error && storageAccessLost(error)) { clearAccess(error); return }
      if (error instanceof ApiError && error.code === 'STORAGE_FILE_NOT_FOUND') {
        setResult(null)
        setPreviewFile(current => (current?.id === file.id ? null : current))
        refresh()
      }
      setActionError(error instanceof Error ? error.message : t('errors.INTERNAL_ERROR'))
    } finally {
      if (downloadRequest.current === controller) {
        downloadRequest.current = null
        if (!controller.signal.aborted) setDownloading(null)
      }
    }
  }

  function askDelete(name: string, fileId?: string) {
    confirm.ask({
      name,
      title: t(fileId ? 'storage.deleteFile' : 'storage.deleteCollection'),
      description: t(fileId ? 'storage.deleteFileDescription' : 'storage.deleteCollectionDescription'),
      onConfirm: async () => {
        const controller = new AbortController()
        deleteRequest.current = controller
        try {
          await api(fileId ? fileUrl(id, fileId) : url, { method: 'DELETE', signal: controller.signal })
          if (controller.signal.aborted) return
          if (fileId) {
            setActionError('')
            setFileError('')
            setUploadNotice('')
            setPreviewFile(current => (current?.id === fileId ? null : current))
            refresh()
          } else {
            onCatalogChange()
            navigate('/storage')
          }
        } catch (error) {
          if (controller.signal.aborted) return
          if (error instanceof Error && storageAccessLost(error)) { clearAccess(error); return }
          if (error instanceof ApiError && error.code === 'STORAGE_FILE_NOT_FOUND') {
            confirm.close()
            setResult(null)
            setActionError(error.message)
            refresh()
            return
          }
          if (error instanceof ApiError && error.code === 'STORAGE_COLLECTION_NOT_EMPTY') refresh()
          throw error
        } finally {
          if (deleteRequest.current === controller) deleteRequest.current = null
        }
      },
    })
  }

  async function createQuickShare(input: StorageShareCreateInput) {
    setShareSaving(true)
    setShareError('')
    try {
      const created = await api<StorageShareCreated>(collectionSharesUrl(id), { method: 'POST', json: input })
      setSharesRevision(previous => previous + 1)
      setQuickShare({ kind: 'link', url: storageShareUrl(created.token) })
    } catch (error) {
      if (error instanceof Error && storageAccessLost(error)) {
        clearAccess(error)
        return
      }
      setShareError(error instanceof Error ? error.message : t('errors.INTERNAL_ERROR'))
    } finally {
      setShareSaving(false)
    }
  }

  const usage = detail?.usage
  const teamName = detail ? (detail.team_id ? teams?.find(team => team.id === detail.team_id)?.name ?? t('dataset.team') : t('dataset.personal')) : ''
  const size = (bytes: number) => fileSize(bytes, i18n.language)

  const actionsMenu = detail?.can_write && usage ? <DropdownMenu modal={false}>
    <DropdownMenuTrigger asChild>
      <Button variant={mobileDetail ? 'ghost' : 'outline'} size="icon" aria-label={t('storage.collectionActions')}><MoreHorizontal /></Button>
    </DropdownMenuTrigger>
    <DropdownMenuContent align="end" className="w-max max-w-(--radix-dropdown-menu-content-available-width)">
      <DropdownMenuItem variant="destructive" disabled={usage.files > 0} onSelect={() => askDelete(detail.name)}>
        <Trash2 /><span>{t('storage.deleteCollection')}</span>
      </DropdownMenuItem>
      {usage.files > 0 && <>
        <DropdownMenuSeparator />
        <DropdownMenuLabel className="max-w-64 text-xs font-normal text-muted-foreground">
          {t('storage.deleteCollectionNonEmpty')}
        </DropdownMenuLabel>
      </>}
    </DropdownMenuContent>
  </DropdownMenu> : null

  const mobileHeader = mobileDetail ? <header data-testid="storage-mobile-header" className="flex h-14 shrink-0 items-center gap-2 border-b bg-background px-2">
    <Tip tip={t('storage.backToStorage')}>
      <Button variant="ghost" size="icon" asChild>
        <Link to="/storage" id="storage-back-btn" aria-label={t('storage.backToStorage')}><ArrowLeft /></Link>
      </Button>
    </Tip>
    <div className="min-w-0 flex-1">
      <h1 id="storage-collection-name" className="truncate text-sm font-semibold">{detail ? detail.name : t('storage.title')}</h1>
      {detail && usage && <p className="truncate text-xs tabular-nums text-muted-foreground">
        {teamName} · {t('storage.fileUsage', { used: usage.files, limit: usage.file_limit })} · {t('storage.byteUsage', { used: size(usage.bytes), limit: size(usage.byte_limit) })}
      </p>}
    </div>
    {detail?.can_write && <div className="flex shrink-0 items-center gap-1">
      <Tip tip={t('storage.uploadFile')}>
        <Button type="button" variant="outline" size="icon" aria-label={t('storage.uploadFile')} onClick={() => setUploadOpen(true)}><Upload /></Button>
      </Tip>
      {actionsMenu}
    </div>}
  </header> : null

  if (detailError) return <section className="flex min-w-0 flex-col">
    {mobileHeader}
    <div className="p-4 md:p-6">
      <Alert variant="destructive">
        <AlertDescription>
          <span>{detailError}</span>
          <Button variant="outline" onClick={() => setDetailError('')}>{t('common.retry')}</Button>
        </AlertDescription>
      </Alert>
    </div>
  </section>

  if (!detail || !usage) return <section className="flex min-w-0 flex-col">
    {mobileHeader}
    <div role="status" className="space-y-3 p-4 md:p-6">
      <span className="sr-only">{t('common.loading')}</span><Skeleton className="h-7 w-44" /><Skeleton className="h-24 w-full" />
    </div>
  </section>

  const filesContent = <div className="space-y-4">
    {!detail.can_write && <Alert><Info /><AlertDescription>{t('storage.readOnly')}</AlertDescription></Alert>}

    <div className="flex items-center justify-between gap-2">
      <div className="relative min-w-0 flex-1 sm:max-w-xs">
        <Search aria-hidden="true" className="pointer-events-none absolute top-1/2 left-2.5 size-4 -translate-y-1/2 text-muted-foreground" />
        <Input type="search" className="pl-8" aria-label={t('storage.search')} placeholder={t('storage.search')}
          value={query} maxLength={255} onChange={event => {
            setQuery(event.target.value)
            setOffset(0)
            setFileError('')
          }} />
      </div>
      <div role="group" aria-label={t('storage.viewMode')} className="flex shrink-0 items-center gap-1">
        <Button type="button" variant={view === 'list' ? 'secondary' : 'outline'}
          aria-pressed={view === 'list'} onClick={() => changeView('list')}>
          <LayoutList /><span className="max-sm:sr-only">{t('storage.listView')}</span>
        </Button>
        <Button type="button" variant={view === 'grid' ? 'secondary' : 'outline'}
          aria-pressed={view === 'grid'} onClick={() => changeView('grid')}>
          <LayoutGrid /><span className="max-sm:sr-only">{t('storage.gridView')}</span>
        </Button>
      </div>
    </div>

    {uploadNotice && <p role="status" className="wrap-anywhere text-sm text-success">{uploadNotice}</p>}
    {actionError && <Alert variant="destructive"><AlertDescription>{actionError}</AlertDescription></Alert>}
    {fileError && <Alert variant="destructive"><AlertDescription>
      <span>{fileError}</span><Button variant="outline" onClick={() => { setFileError(''); refresh() }}>{t('common.retry')}</Button>
    </AlertDescription></Alert>}
    {!files && !fileError && <p role="status" className="text-sm text-muted-foreground">{t('common.loading')}</p>}

    {files && files.items.length === 0 && !fileError && <Empty className="border border-dashed">
      <EmptyHeader>
        <EmptyMedia variant="icon">{search ? <SearchX /> : <FolderOpen />}</EmptyMedia>
        <EmptyTitle>{t(search ? 'storage.noMatches' : 'storage.noFiles')}</EmptyTitle>
        {!search && detail.can_write && <EmptyDescription>{t('storage.noFilesDescription')}</EmptyDescription>}
      </EmptyHeader>
      {!search && detail.can_write && <EmptyContent>
        <Button type="button" onClick={() => setUploadOpen(true)}><Upload />{t('storage.uploadFile')}</Button>
      </EmptyContent>}
    </Empty>}

    {!!files?.items.length && view === 'list' && <div className="rounded-lg border">
      <Table className="table-fixed">
        <TableHeader><TableRow>
          <TableHead>{t('storage.fileName')}</TableHead>
          <TableHead className="hidden w-28 text-right sm:table-cell">{t('storage.fileSize')}</TableHead>
          <TableHead className="hidden w-52 lg:table-cell">{t('storage.uploadedAt')}</TableHead>
          <TableHead className="w-40 text-right"><span className="sr-only">{t('storage.actions')}</span></TableHead>
        </TableRow></TableHeader>
        <TableBody>{files.items.map(file => <TableRow key={file.id}>
          <TableCell className="whitespace-normal">
            <div className="flex min-w-0 items-center gap-3">
              <StorageFileIcon name={file.name} contentType={file.content_type} />
              <div className="min-w-0">
                <button type="button" onClick={() => setPreviewFile(file)}
                  className="max-w-full rounded-xs text-left font-medium wrap-anywhere hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none">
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
              <Button variant="ghost" size="icon" aria-label={t('storage.previewNamed', { name: file.name })}
                onClick={() => setPreviewFile(file)}><Eye /></Button>
              <Button variant="ghost" size="icon" aria-label={t('storage.downloadNamed', { name: file.name })}
                disabled={downloading !== null} onClick={() => void download(file)}>
                {downloading === file.id ? <Loader2 className="animate-spin" /> : <Download />}
              </Button>
              {detail.can_write && <Button variant="ghost" size="icon"
                aria-label={t('storage.shareNamed', { name: file.name })}
                onClick={() => { setShareError(''); setQuickShare({ kind: 'create', file }) }}><Link2 /></Button>}
              {detail.can_write && <Button variant="ghost" size="icon" className="text-destructive"
                aria-label={t('storage.deleteNamed', { name: file.name })}
                onClick={() => askDelete(file.name, file.id)}><Trash2 /></Button>}
            </div>
          </TableCell>
        </TableRow>)}</TableBody>
      </Table>
    </div>}

    {!!files?.items.length && view === 'grid' && <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
      {files.items.map(file => <Card key={file.id} size="sm" className="justify-between">
        <CardHeader>
          <div className="flex items-center gap-2">
            <StorageFileIcon name={file.name} contentType={file.content_type} size="lg" />
            <Badge variant="outline" size="sm">{fileExtensionBadge(file.name, file.content_type)}</Badge>
          </div>
          <CardAction className="flex items-center gap-0.5">
            <Button variant="ghost" size="icon-sm" aria-label={t('storage.previewNamed', { name: file.name })}
              onClick={() => setPreviewFile(file)}><Eye /></Button>
            <Button variant="ghost" size="icon-sm" aria-label={t('storage.downloadNamed', { name: file.name })}
              disabled={downloading !== null} onClick={() => void download(file)}>
              {downloading === file.id ? <Loader2 className="animate-spin" /> : <Download />}
            </Button>
            {detail.can_write && <Button variant="ghost" size="icon-sm"
              aria-label={t('storage.shareNamed', { name: file.name })}
              onClick={() => { setShareError(''); setQuickShare({ kind: 'create', file }) }}><Link2 /></Button>}
            {detail.can_write && <Button variant="ghost" size="icon-sm" className="text-destructive"
              aria-label={t('storage.deleteNamed', { name: file.name })}
              onClick={() => askDelete(file.name, file.id)}><Trash2 /></Button>}
          </CardAction>
        </CardHeader>
        <CardContent className="min-w-0 space-y-1">
          <button type="button" onClick={() => setPreviewFile(file)}
            className="max-w-full rounded-xs text-left font-medium wrap-anywhere hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-none">
            {file.name}
          </button>
          <p className="truncate text-xs text-muted-foreground">{file.content_type}</p>
        </CardContent>
        <CardFooter className="justify-between gap-2 text-xs tabular-nums text-muted-foreground">
          <span>{size(file.size)}</span>
          <span className="truncate">{fmtDate(file.created)}</span>
        </CardFooter>
      </Card>)}
    </div>}

    {files?.next_offset != null && <Button variant="outline" disabled={Boolean(offset && offset === files.next_offset)}
      onClick={() => { setFileError(''); setOffset(files.next_offset!) }}>{t('storage.moreFiles')}</Button>}
  </div>

  return <section className={cn('min-w-0', mobileDetail ? 'flex flex-col' : 'space-y-3')} aria-labelledby="storage-collection-name">
    {mobileHeader}
    {!mobileDetail && <div className="flex flex-wrap items-start justify-between gap-3 px-4 pt-4 md:px-6">
      <div className="min-w-0 space-y-1">
        <div className="flex items-center gap-1 text-xs text-muted-foreground">
          <Link to="/storage" className="hover:text-foreground">{t('storage.title')}</Link>
          <ChevronRight aria-hidden="true" className="size-3 shrink-0" />
          <span className="truncate" aria-current="page">{detail.name}</span>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <h2 id="storage-collection-name" className="text-2xl font-semibold tracking-tight wrap-anywhere">{detail.name}</h2>
          <Badge variant="secondary" className="max-w-full whitespace-normal wrap-anywhere">{teamName}</Badge>
        </div>
        <div className="flex flex-wrap items-baseline gap-x-2 gap-y-1 text-xs tabular-nums text-muted-foreground">
          <span>{t('storage.fileUsage', { used: usage.files, limit: usage.file_limit })}</span>
          <span aria-hidden="true">·</span>
          <span>{t('storage.byteUsage', { used: size(usage.bytes), limit: size(usage.byte_limit) })}</span>
        </div>
      </div>
      {detail.can_write && <div className="flex shrink-0 items-center gap-2">
        <Button type="button" onClick={() => setUploadOpen(true)}><Upload />{t('storage.uploadFile')}</Button>
        {actionsMenu}
      </div>}
    </div>}

    {detail.can_write ? <Tabs value={tab} onValueChange={value => onTabChange?.(value as 'files' | 'access' | 'shares')} className="gap-0">
      <TabsList variant="panel" className={cn(!mobileDetail && 'border-t')} aria-label={t('storage.title')}>
        <TabsTrigger value="files" className="flex-none">{t('storage.filesTab')}</TabsTrigger>
        <TabsTrigger value="access" className="flex-none">{t('storage.accessTab')}</TabsTrigger>
        <TabsTrigger value="shares" className="flex-none">{t('storage.sharesTab')}</TabsTrigger>
      </TabsList>
      <TabsContent value="files" className="p-4 md:px-6">{filesContent}</TabsContent>
      <TabsContent value="access" className="p-4 md:px-6">
        <StorageAccessPanel collectionId={id} workflow={grantWorkflow} onAccessLost={clearAccess} />
      </TabsContent>
      <TabsContent value="shares" className="p-4 md:px-6">
        <StorageSharesPanel collectionId={id} collectionName={detail.name} revision={sharesRevision} onAccessLost={clearAccess} />
      </TabsContent>
    </Tabs> : <div className={cn(!mobileDetail && 'border-t', 'p-4 md:px-6')}>{filesContent}</div>}

    {uploadOpen && detail.can_write && <StorageUploadDialog
      collectionName={detail.name}
      url={`${url}/files`}
      maxBytes={usage.upload_byte_limit}
      onClose={() => setUploadOpen(false)}
      onAccessLost={clearAccess}
      onUploaded={name => {
        setFileError('')
        setActionError('')
        setUploadNotice(t('storage.uploaded', { name }))
        onTabChange?.('files')
        refresh()
      }}
    />}

    {previewFile && <StorageFilePreviewDialog
      collectionId={id}
      file={previewFile}
      downloading={downloading !== null}
      onClose={() => setPreviewFile(null)}
      onDownload={file => { void download(file) }}
      onAccessLost={clearAccess}
      onMissing={message => {
        setResult(null)
        setActionError(message)
        refresh()
      }}
    />}

    {quickShare && <Dialog open onOpenChange={open => { if (!open && !shareSaving) setQuickShare(null) }}>
      <DialogContent className="flex max-h-[calc(100dvh-2rem)] min-w-0 flex-col sm:max-w-lg">
        {quickShare.kind === 'create' && <StorageShareCreateDialog
          collectionId={id}
          collectionName={detail.name}
          initialFile={quickShare.file}
          saving={shareSaving}
          error={shareError}
          onClearError={() => setShareError('')}
          onAccessLost={clearAccess}
          onCreate={input => { void createQuickShare(input) }}
          onClose={() => { if (!shareSaving) setQuickShare(null) }}
        />}
        {quickShare.kind === 'link' && <StorageShareLinkDialog url={quickShare.url} rotated={false} />}
      </DialogContent>
    </Dialog>}

    {confirm.dialog}
  </section>
}
