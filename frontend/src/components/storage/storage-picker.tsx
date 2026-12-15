import { useCallback, useEffect, useState } from 'react'
import { AlertTriangle, Search } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { api } from '@/lib/api'
import {
  collectionGrantUrl, collectionsUrl, collectionUrl, fileSize, fileUrl, mergeStoragePermission, storageAccessLost, storagePermissionAllows,
  type StorageCatalog, type StorageCollection, type StorageFile, type StorageGrantPermission, type StorageGrantStatus,
  type StoragePage,
} from '@/lib/storage'

export function useStorageCollections(active: boolean) {
  const [collections, setCollections] = useState<StorageCollection[] | null>(null)
  const [nextOffset, setNextOffset] = useState<number | null>(null)
  const [error, setError] = useState('')
  const [loadingMore, setLoadingMore] = useState(false)

  useEffect(() => {
    if (!active) return
    const controller = new AbortController()
    setError('')
    void api<StorageCatalog>(collectionsUrl, { signal: controller.signal }).then(page => {
      if (controller.signal.aborted) return
      setCollections(page.items)
      setNextOffset(page.next_offset)
    }).catch((failure: Error) => {
      if (!controller.signal.aborted) setError(failure.message)
    })
    return () => controller.abort()
  }, [active])

  async function loadMore() {
    if (nextOffset == null || loadingMore) return
    setLoadingMore(true)
    try {
      const page = await api<StorageCatalog>(`${collectionsUrl}?offset=${nextOffset}`)
      setCollections(prev => prev ? [...prev, ...page.items.filter(item => !prev.some(c => c.id === item.id))] : page.items)
      setNextOffset(page.next_offset)
    } catch (failure) {
      setError((failure as Error).message)
    } finally {
      setLoadingMore(false)
    }
  }

  return { collections, nextOffset, error, loadingMore, loadMore }
}

export function useStorageGrantCheck(active: boolean, collectionId: string, wid?: string) {
  const [status, setStatus] = useState<StorageGrantStatus | null>(null)
  const [error, setError] = useState('')
  const [tick, setTick] = useState(0)
  const refresh = useCallback(() => setTick(n => n + 1), [])

  useEffect(() => {
    window.addEventListener('focus', refresh)
    return () => window.removeEventListener('focus', refresh)
  }, [refresh])

  useEffect(() => {
    if (!active || !collectionId || !wid) {
      setStatus(null)
      setError('')
      return
    }
    const controller = new AbortController()
    setError('')
    void api<StorageGrantStatus>(collectionGrantUrl(collectionId, wid), { signal: controller.signal }).then(next => {
      if (!controller.signal.aborted) setStatus(next)
    }).catch((failure: Error) => {
      if (controller.signal.aborted) return
      setStatus(null)
      setError(failure.message)
    })
    return () => controller.abort()
  }, [active, collectionId, wid, tick])

  return { status, error, refresh }
}

export function StorageCollectionSelect({
  id, collectionId, collections, nextOffset, error, loadingMore, disabled, onSelect, onLoadMore,
}: {
  id: string
  collectionId: string
  collections: StorageCollection[] | null
  nextOffset: number | null
  error: string
  loadingMore: boolean
  disabled?: boolean
  onSelect: (value: string) => void
  onLoadMore: () => void
}) {
  const { t } = useTranslation()
  const unavailable = !!collectionId && (
    !!error || (collections !== null && !collections.some(c => c.id === collectionId) && nextOffset === null)
  )
  return <div className="grid gap-1.5">
    <Label htmlFor={id} className="text-xs">{t('storage.collection')}</Label>
    <Select value={collectionId} disabled={disabled} onValueChange={onSelect}>
      <SelectTrigger id={id} className="w-full">
        <SelectValue placeholder={t('storage.chooseCollection')} />
      </SelectTrigger>
      <SelectContent emptyMessage={error || (collections === null ? t('common.loading') : t('storage.noCollections'))}>
        {unavailable && <SelectItem value={collectionId} disabled>{t('storage.unavailableCollection')}</SelectItem>}
        {collections?.map(item => <SelectItem key={item.id} value={item.id}>{item.name}</SelectItem>)}
      </SelectContent>
    </Select>
    {nextOffset != null && <Button type="button" variant="ghost" size="sm" disabled={disabled || loadingMore}
      onClick={onLoadMore}>{t('storage.moreCollections')}</Button>}
    {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
    {unavailable && !error && <Alert variant="warning"><AlertTriangle />
      <AlertDescription>{t('storage.unavailableCollectionHint')}</AlertDescription>
    </Alert>}
  </div>
}

export function StorageGrantNotice({
  collectionId, wid, required, status, error, disabled, onGranted,
}: {
  collectionId: string
  wid?: string
  required: StorageGrantPermission
  status: StorageGrantStatus | null
  error: string
  disabled?: boolean
  onGranted?: () => void
}) {
  const { t } = useTranslation()
  const [granting, setGranting] = useState(false)
  const [actionError, setActionError] = useState('')
  useEffect(() => { setActionError('') }, [collectionId, wid, required])

  if (!collectionId) return null
  const current = status?.granted ? (status.permission ?? 'read') : null
  const missingPermission = !!status && (!status.granted || !storagePermissionAllows(current, required))
  const missingKey = required === 'read_write'
    ? 'storage.grantReadWriteMissing'
    : required === 'write'
      ? 'storage.grantWriteMissing'
      : 'storage.grantMissing'
  const canGrant = !!(missingPermission && status.in_scope && status.can_manage && wid)
  const target = mergeStoragePermission(current, required)

  async function grantInline() {
    if (!wid || granting) return
    setGranting(true)
    setActionError('')
    try {
      await api(collectionGrantUrl(collectionId, wid), { method: 'PUT', json: { permission: target } })
      onGranted?.()
    } catch (failure) {
      setActionError(failure instanceof Error ? failure.message : t('errors.INTERNAL_ERROR'))
    } finally {
      setGranting(false)
    }
  }

  return <>
    {!wid && <p className="text-xs text-muted-foreground">{t('storage.saveForGrant')}</p>}
    {error && <Alert variant="warning"><AlertTriangle /><AlertDescription>{error}</AlertDescription></Alert>}
    {missingPermission && <Alert variant="warning"><AlertTriangle />
      <AlertDescription className="space-y-2">
        <p>{t(status.in_scope ? missingKey : 'storage.grantOutOfScope')}</p>
        {canGrant && wid && <div className="flex flex-wrap items-center gap-2">
          <Button type="button" size="sm" disabled={disabled || granting} onClick={() => void grantInline()}>
            {t(`storage.grantNow.${target}`)}
          </Button>
          <Button variant="outline" size="sm" asChild>
            <Link to={`/storage/${encodeURIComponent(collectionId)}?tab=access&workflow=${encodeURIComponent(wid)}`}
              target="_blank" rel="noopener">{t('datasetNode.grantShortcut')}</Link>
          </Button>
        </div>}
        {actionError && <p role="alert" className="text-xs text-destructive">{actionError}</p>}
      </AlertDescription>
    </Alert>}
  </>
}

export function StorageFilePicker({
  idp, collectionId, fileId, disabled, active, onSelect,
}: {
  idp: string
  collectionId: string
  fileId: string
  disabled?: boolean
  active: boolean
  onSelect: (fileId: string) => void
}) {
  const { t, i18n } = useTranslation()
  const [query, setQuery] = useState('')
  const [files, setFiles] = useState<StoragePage<StorageFile> | null>(null)
  const [offset, setOffset] = useState(0)
  const [error, setError] = useState('')
  const [resolved, setResolved] = useState<StorageFile | null>(null)
  const [missing, setMissing] = useState(false)
  const search = query.trim()

  useEffect(() => {
    setQuery('')
    setOffset(0)
    setFiles(null)
    setResolved(null)
    setMissing(false)
  }, [collectionId])

  useEffect(() => {
    if (!active || !collectionId) {
      setFiles(null)
      setError('')
      return
    }
    const controller = new AbortController()
    const params = new URLSearchParams({ q: search, offset: String(offset) })
    setError('')
    void api<StoragePage<StorageFile>>(`${collectionUrl(collectionId)}/files?${params}`, { signal: controller.signal }).then(page => {
      if (controller.signal.aborted) return
      setFiles(previous => ({
        ...page,
        items: offset && previous
          ? [...previous.items, ...page.items.filter(item => !previous.items.some(existing => existing.id === item.id))]
          : page.items,
      }))
    }).catch((failure: Error) => {
      if (controller.signal.aborted) return
      setFiles(null)
      setResolved(null)
      setError(failure.message)
    })
    return () => controller.abort()
  }, [active, collectionId, search, offset])

  useEffect(() => {
    if (!active || !collectionId || !fileId) {
      setResolved(null)
      setMissing(false)
      return
    }
    const inPage = files?.items.find(item => item.id === fileId)
    if (inPage) {
      setResolved(inPage)
      setMissing(false)
      return
    }
    const controller = new AbortController()
    setMissing(false)
    void api<StorageFile>(fileUrl(collectionId, fileId), { signal: controller.signal }).then(file => {
      if (!controller.signal.aborted) {
        setResolved(file)
        setMissing(false)
      }
    }).catch((failure: Error) => {
      if (controller.signal.aborted) return
      setResolved(null)
      if (!storageAccessLost(failure)) setMissing(true)
    })
    return () => controller.abort()
  }, [active, collectionId, fileId, files])

  const visible = files?.items ?? []
  const options = resolved && !visible.some(item => item.id === resolved.id) ? [resolved, ...visible] : visible

  return <div className="grid gap-1.5">
    <Label htmlFor={`${idp}-search`} className="text-xs">{t('storage.fileName')}</Label>
    <div className="relative flex items-center">
      <Search aria-hidden="true" className="pointer-events-none absolute left-2.5 size-3.5 text-muted-foreground" />
      <Input id={`${idp}-search`} type="search" className="pl-8" disabled={disabled}
        placeholder={t('storage.search')} value={query} maxLength={255}
        onChange={event => { setQuery(event.target.value); setOffset(0) }} />
    </div>
    <Select value={fileId} disabled={disabled} onValueChange={onSelect}>
      <SelectTrigger id={`${idp}-file`} aria-label={t('storage.chooseFile')} className="w-full">
        <SelectValue placeholder={t('storage.chooseFile')} />
      </SelectTrigger>
      <SelectContent emptyMessage={error || (files === null ? t('common.loading') : t(search ? 'storage.noMatches' : 'storage.noFiles'))}>
        {fileId && missing && <SelectItem value={fileId} disabled>{t('storage.unavailableFile')}</SelectItem>}
        {options.map(item => <SelectItem key={item.id} value={item.id}>
          {item.name} ({fileSize(item.size, i18n.language)})
        </SelectItem>)}
      </SelectContent>
    </Select>
    {files?.next_offset != null && <Button type="button" variant="ghost" size="sm" disabled={disabled}
      onClick={() => setOffset(files.next_offset!)}>{t('storage.moreFiles')}</Button>}
    {resolved && <p className="text-[11px] text-muted-foreground wrap-anywhere">
      {resolved.name} · {resolved.content_type} · {fileSize(resolved.size, i18n.language)}
    </p>}
    {fileId && missing && <Alert variant="warning"><AlertTriangle />
      <AlertDescription>{t('storage.unavailableFileHint')}</AlertDescription>
    </Alert>}
    {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
  </div>
}
