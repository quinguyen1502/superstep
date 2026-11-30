import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { Download, File, FolderOpen, Info, Loader2, Search, SearchX, Trash2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Empty, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from '@/components/ui/empty'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { useConfirmDelete } from '@/components/use-confirm-delete'
import { api, ApiError } from '@/lib/api'
import { fmtDate } from '@/lib/i18n'
import { type Team } from '@/lib/rbac'
import { collectionUrl, fileSize, fileUrl, storageAccessLost, type StorageDetail, type StorageFile, type StoragePage } from '@/lib/storage'
import { StorageUpload } from './storage-upload'

type FileResult = { search: string; page: StoragePage<StorageFile> }

export function StorageCollectionPanel({ id, teams, onCatalogChange }: {
  id: string
  teams: Team[] | null
  onCatalogChange: () => void
}) {
  const { t, i18n } = useTranslation()
  const navigate = useNavigate()
  const confirm = useConfirmDelete('storage-delete')
  const [revision, setRevision] = useState(0)
  const [detail, setDetail] = useState<StorageDetail | null>(null)
  const [detailError, setDetailError] = useState('')
  const [query, setQuery] = useState('')
  const [offset, setOffset] = useState(0)
  const [result, setResult] = useState<FileResult | null>(null)
  const [fileError, setFileError] = useState('')
  const [actionError, setActionError] = useState('')
  const [downloading, setDownloading] = useState<string | null>(null)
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
      const objectUrl = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = objectUrl
      link.download = file.name
      link.click()
      setTimeout(() => URL.revokeObjectURL(objectUrl), 0)
    } catch (error) {
      if (controller.signal.aborted) return
      if (error instanceof Error && storageAccessLost(error)) { clearAccess(error); return }
      if (error instanceof ApiError && error.code === 'STORAGE_FILE_NOT_FOUND') {
        setResult(null)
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

  if (detailError) return <Alert variant="destructive">
    <AlertDescription>
      <span>{detailError}</span>
      <Button variant="outline" onClick={() => setDetailError('')}>{t('common.retry')}</Button>
    </AlertDescription>
  </Alert>
  if (!detail) return <div role="status" className="space-y-3">
    <span className="sr-only">{t('common.loading')}</span><Skeleton className="h-7 w-44" /><Skeleton className="h-24 w-full" />
  </div>

  const usage = detail.usage
  const teamName = detail.team_id ? teams?.find(team => team.id === detail.team_id)?.name ?? t('dataset.team') : t('dataset.personal')
  const size = (bytes: number) => fileSize(bytes, i18n.language)
  return <section className="min-w-0 space-y-4" aria-labelledby="storage-collection-name">
    <div className="flex items-start justify-between gap-3">
      <div className="min-w-0 space-y-1">
        <div className="flex flex-wrap items-center gap-2">
          <h2 id="storage-collection-name" className="text-xl font-semibold wrap-anywhere">{detail.name}</h2>
          <Badge variant="secondary" className="max-w-full whitespace-normal wrap-anywhere">{teamName}</Badge>
        </div>
        <div className="flex flex-wrap gap-x-3 gap-y-1 text-sm tabular-nums text-muted-foreground">
          <span>{t('storage.fileUsage', { used: usage.files, limit: usage.file_limit })}</span>
          <span>{t('storage.byteUsage', { used: size(usage.bytes), limit: size(usage.byte_limit) })}</span>
        </div>
      </div>
      {detail.can_write && usage.files === 0 && <Button variant="outline" size="icon" aria-label={t('storage.deleteCollection')}
        onClick={() => askDelete(detail.name)}><Trash2 /></Button>}
    </div>
    {detail.can_write
      ? <StorageUpload url={`${url}/files`} maxBytes={usage.upload_byte_limit} onUploaded={() => {
        setFileError('')
        setActionError('')
        refresh()
      }} onAccessLost={clearAccess} />
      : <Alert><Info /><AlertDescription>{t('storage.readOnly')}</AlertDescription></Alert>}
    <div className="relative flex h-11 items-center">
      <Search aria-hidden="true" className="pointer-events-none absolute left-2.5 size-4 text-muted-foreground" />
      <Input type="search" className="pl-8 sm:max-w-xs" aria-label={t('storage.search')} placeholder={t('storage.search')}
        value={query} maxLength={255} onChange={event => {
          setQuery(event.target.value)
          setOffset(0)
          setFileError('')
        }} />
    </div>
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
    </Empty>}
    {!!files?.items.length && <div className="rounded-lg border">
      <Table className="table-fixed">
        <TableHeader><TableRow>
          <TableHead>{t('storage.fileName')}</TableHead>
          <TableHead className="hidden w-28 sm:table-cell">{t('storage.fileSize')}</TableHead>
          <TableHead className="hidden w-52 lg:table-cell">{t('storage.uploadedAt')}</TableHead>
          <TableHead className="w-22 text-right"><span className="sr-only">{t('storage.actions')}</span></TableHead>
        </TableRow></TableHeader>
        <TableBody>{files.items.map(file => <TableRow key={file.id}>
          <TableCell className="whitespace-normal">
            <div className="flex min-w-0 items-start gap-2">
              <File aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-muted-foreground" />
              <div className="min-w-0">
                <div className="font-medium wrap-anywhere">{file.name}</div>
                <div className="text-xs wrap-anywhere text-muted-foreground">
                  {file.content_type}<span className="sm:hidden"> · {size(file.size)}</span>
                </div>
              </div>
            </div>
          </TableCell>
          <TableCell className="hidden tabular-nums sm:table-cell">{size(file.size)}</TableCell>
          <TableCell className="hidden lg:table-cell">{fmtDate(file.created)}</TableCell>
          <TableCell>
            <div className="flex items-center justify-end gap-1">
              <Button variant="ghost" size="icon" aria-label={t('storage.downloadNamed', { name: file.name })}
                disabled={downloading !== null} onClick={() => void download(file)}>
                {downloading === file.id ? <Loader2 className="animate-spin" /> : <Download />}
              </Button>
              {detail.can_write && <Button variant="ghost" size="icon" aria-label={t('storage.deleteNamed', { name: file.name })}
                onClick={() => askDelete(file.name, file.id)}><Trash2 /></Button>}
            </div>
          </TableCell>
        </TableRow>)}</TableBody>
      </Table>
    </div>}
    {files?.next_offset != null && <Button variant="outline" disabled={Boolean(offset && offset === files.next_offset)}
      onClick={() => { setFileError(''); setOffset(files.next_offset!) }}>{t('storage.moreFiles')}</Button>}
    {confirm.dialog}
  </section>
}
