import { useEffect, useState } from 'react'
import { AlertTriangle, Search } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Switch } from '@/components/ui/switch'
import { StateFieldPicker } from '@/components/state-field-action'
import type { TemplateField } from '@/components/template-editor'
import { api } from '@/lib/api'
import {
  collectionGrantUrl, collectionsUrl, collectionUrl, fileSize, fileUrl, storageAccessLost,
  type StorageCatalog, type StorageCollection, type StorageFile, type StorageFileBinding, type StorageFileSource,
  type StorageGrantStatus, type StoragePage,
} from '@/lib/storage'

export function isStorageBindingValid(binding: unknown, fields: TemplateField[]): boolean {
  if (!binding || typeof binding !== 'object') return false
  const b = binding as Partial<StorageFileBinding>
  if (typeof b.collection_id !== 'string' || !b.collection_id.trim()) return false
  if (b.source === 'file') return typeof b.file_id === 'string' && !!b.file_id.trim()
  if (b.source === 'input') {
    if (typeof b.field !== 'string' || !b.field.trim()) return false
    if (!fields.length) return true
    return fields.some(f => f.name === b.field && f.type === 'string')
  }
  return false
}

export function StorageFileSettings({ idp, wid, data: d, fields, readOnly, storageEnabled, onChange }: {
  idp: string
  wid?: string
  data: Record<string, any>
  fields: TemplateField[]
  readOnly?: boolean
  storageEnabled: boolean
  onChange: (patch: Record<string, unknown>) => void
}) {
  const { t, i18n } = useTranslation()
  const binding = d.storage_file && typeof d.storage_file === 'object' ? (d.storage_file as Partial<StorageFileBinding>) : null
  const enabled = d.storage_file != null
  const collectionId = typeof binding?.collection_id === 'string' ? binding.collection_id : ''
  const source: StorageFileSource = binding?.source === 'input' ? 'input' : 'file'
  const fileId = typeof binding?.file_id === 'string' ? binding.file_id : ''
  const field = typeof binding?.field === 'string' ? binding.field : ''

  const [collections, setCollections] = useState<StorageCollection[] | null>(null)
  const [nextCollections, setNextCollections] = useState<number | null>(null)
  const [collectionsError, setCollectionsError] = useState('')
  const [loadingMoreCollections, setLoadingMoreCollections] = useState(false)

  const [grantStatus, setGrantStatus] = useState<StorageGrantStatus | null>(null)
  const [grantError, setGrantError] = useState('')

  const [query, setQuery] = useState('')
  const [files, setFiles] = useState<StoragePage<StorageFile> | null>(null)
  const [filesOffset, setFilesOffset] = useState(0)
  const [filesError, setFilesError] = useState('')
  const [resolvedFile, setResolvedFile] = useState<StorageFile | null>(null)
  const [fileMissing, setFileMissing] = useState(false)

  useEffect(() => {
    if (!enabled || !storageEnabled) return
    const controller = new AbortController()
    setCollectionsError('')
    void api<StorageCatalog>(collectionsUrl, { signal: controller.signal }).then(page => {
      if (controller.signal.aborted) return
      setCollections(page.items)
      setNextCollections(page.next_offset)
    }).catch((error: Error) => {
      if (!controller.signal.aborted) setCollectionsError(error.message)
    })
    return () => controller.abort()
  }, [enabled, storageEnabled])

  useEffect(() => {
    if (!enabled || !storageEnabled || !collectionId || !wid) {
      setGrantStatus(null)
      setGrantError('')
      return
    }
    const controller = new AbortController()
    setGrantError('')
    void api<StorageGrantStatus>(collectionGrantUrl(collectionId, wid), { signal: controller.signal }).then(status => {
      if (!controller.signal.aborted) setGrantStatus(status)
    }).catch((error: Error) => {
      if (controller.signal.aborted) return
      setGrantStatus(null)
      if (storageAccessLost(error)) {
        setFiles(null)
        setResolvedFile(null)
      }
      setGrantError(error.message)
    })
    return () => controller.abort()
  }, [enabled, storageEnabled, collectionId, wid])

  const search = query.trim()
  useEffect(() => {
    if (!enabled || !storageEnabled || !collectionId || source !== 'file') {
      setFiles(null)
      setFilesError('')
      return
    }
    const controller = new AbortController()
    const params = new URLSearchParams({ q: search, offset: String(filesOffset) })
    setFilesError('')
    void api<StoragePage<StorageFile>>(`${collectionUrl(collectionId)}/files?${params}`, { signal: controller.signal }).then(page => {
      if (controller.signal.aborted) return
      setFiles(previous => ({
        ...page,
        items: filesOffset && previous
          ? [...previous.items, ...page.items.filter(item => !previous.items.some(existing => existing.id === item.id))]
          : page.items,
      }))
    }).catch((error: Error) => {
      if (controller.signal.aborted) return
      setFiles(null)
      setResolvedFile(null)
      setFilesError(error.message)
    })
    return () => controller.abort()
  }, [enabled, storageEnabled, collectionId, source, search, filesOffset])

  useEffect(() => {
    if (!enabled || !storageEnabled || !collectionId || source !== 'file' || !fileId) {
      setResolvedFile(null)
      setFileMissing(false)
      return
    }
    const inPage = files?.items.find(item => item.id === fileId)
    if (inPage) {
      setResolvedFile(inPage)
      setFileMissing(false)
      return
    }
    const controller = new AbortController()
    setFileMissing(false)
    void api<StorageFile>(fileUrl(collectionId, fileId), { signal: controller.signal }).then(file => {
      if (!controller.signal.aborted) {
        setResolvedFile(file)
        setFileMissing(false)
      }
    }).catch((error: Error) => {
      if (controller.signal.aborted) return
      setResolvedFile(null)
      if (!storageAccessLost(error)) setFileMissing(true)
    })
    return () => controller.abort()
  }, [enabled, storageEnabled, collectionId, source, fileId, files])

  async function loadMoreCollections() {
    if (nextCollections == null || loadingMoreCollections) return
    setLoadingMoreCollections(true)
    try {
      const page = await api<StorageCatalog>(`${collectionsUrl}?offset=${nextCollections}`)
      setCollections(prev => prev ? [...prev, ...page.items.filter(item => !prev.some(c => c.id === item.id))] : page.items)
      setNextCollections(page.next_offset)
    } catch (error) {
      setCollectionsError((error as Error).message)
    } finally {
      setLoadingMoreCollections(false)
    }
  }

  function updateBinding(next: Partial<StorageFileBinding>) {
    onChange({
      storage_file: {
        collection_id: next.collection_id ?? collectionId,
        source: next.source ?? source,
        ...(next.source === 'input' || (next.source === undefined && source === 'input')
          ? { field: next.field ?? field }
          : { file_id: next.file_id ?? fileId }),
      },
    })
  }

  const collectionUnavailable = !!collectionId && (
    !!collectionsError
    || (collections !== null && !collections.some(c => c.id === collectionId) && nextCollections === null)
    || (!!filesError && !files)
  )
  const stringFields = [...new Set([...(field ? [field] : []), ...fields.filter(f => f.type === 'string').map(f => f.name)])]
  const visibleFiles = files?.items ?? []
  const fileOptions = resolvedFile && !visibleFiles.some(item => item.id === resolvedFile.id)
    ? [resolvedFile, ...visibleFiles]
    : visibleFiles

  return <div className="grid gap-2" id={`${idp}-storage`}>
    <div className="flex items-center gap-2">
      <Switch id={`${idp}-storage-enabled`} size="sm" checked={enabled} disabled={readOnly || (!storageEnabled && !enabled)}
        onCheckedChange={checked => onChange({
          storage_file: checked ? { collection_id: '', source: 'file', file_id: '' } : undefined,
        })} />
      <Label htmlFor={`${idp}-storage-enabled`} className="text-xs font-normal">{t('storage.workflowReadToggle')}</Label>
    </div>
    <p className="text-[11px] text-muted-foreground">{t('storage.supportedTypesHint')}</p>

    {enabled && !storageEnabled && <Alert variant="warning"><AlertTriangle /><AlertDescription>{t('errors.STORAGE_DISABLED')}</AlertDescription></Alert>}

    {enabled && storageEnabled && <div className="grid gap-2.5 rounded-md border p-2.5">
      <div className="grid gap-1.5">
        <Label htmlFor={`${idp}-storage-collection`} className="text-xs">{t('storage.collection')}</Label>
        <Select value={collectionId} disabled={readOnly} onValueChange={value => {
          setQuery('')
          setFilesOffset(0)
          setFiles(null)
          setResolvedFile(null)
          setFileMissing(false)
          updateBinding({ collection_id: value, file_id: '' })
        }}>
          <SelectTrigger id={`${idp}-storage-collection`} className="w-full">
            <SelectValue placeholder={t('storage.chooseCollection')} />
          </SelectTrigger>
          <SelectContent emptyMessage={collectionsError || (collections === null ? t('common.loading') : t('storage.noCollections'))}>
            {collectionUnavailable && <SelectItem value={collectionId} disabled>{t('storage.unavailableCollection')}</SelectItem>}
            {collections?.map(item => <SelectItem key={item.id} value={item.id}>{item.name}</SelectItem>)}
          </SelectContent>
        </Select>
        {nextCollections != null && <Button type="button" variant="ghost" size="sm" disabled={readOnly || loadingMoreCollections}
          onClick={() => void loadMoreCollections()}>{t('storage.moreCollections')}</Button>}
        {collectionsError && <Alert variant="destructive"><AlertDescription>{collectionsError}</AlertDescription></Alert>}
        {collectionUnavailable && !collectionsError && <Alert variant="warning"><AlertTriangle />
          <AlertDescription>{t('storage.unavailableCollectionHint')}</AlertDescription>
        </Alert>}
      </div>

      {collectionId && !collectionUnavailable && <>
        {!wid && <p className="text-xs text-muted-foreground">{t('storage.saveForGrant')}</p>}
        {grantError && <Alert variant="warning"><AlertTriangle /><AlertDescription>{grantError}</AlertDescription></Alert>}
        {grantStatus && !grantStatus.granted && <Alert variant="warning"><AlertTriangle />
          <AlertDescription className="space-y-2">
            <p>{t(grantStatus.in_scope ? 'storage.grantMissing' : 'storage.grantOutOfScope')}</p>
            {grantStatus.in_scope && grantStatus.can_manage && wid && <Button variant="outline" size="sm" asChild>
              <Link to={`/storage/${encodeURIComponent(collectionId)}?tab=access&workflow=${encodeURIComponent(wid)}`}
                target="_blank" rel="noopener">{t('datasetNode.grantShortcut')}</Link>
            </Button>}
          </AlertDescription>
        </Alert>}

        <div className="grid gap-1.5">
          <Label htmlFor={`${idp}-storage-source`} className="text-xs">{t('storage.sourceMode')}</Label>
          <Select value={source} disabled={readOnly} onValueChange={value => {
            const nextSource = value as StorageFileSource
            updateBinding(nextSource === 'input'
              ? { source: 'input', field: field || stringFields[0] || '' }
              : { source: 'file', file_id: fileId })
          }}>
            <SelectTrigger id={`${idp}-storage-source`} className="w-full"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="file">{t('storage.sourceFile')}</SelectItem>
              <SelectItem value="input">{t('storage.sourceInput')}</SelectItem>
            </SelectContent>
          </Select>
        </div>

        {source === 'file' ? <div className="grid gap-1.5">
          <Label htmlFor={`${idp}-storage-search`} className="text-xs">{t('storage.fileName')}</Label>
          <div className="relative flex items-center">
            <Search aria-hidden="true" className="pointer-events-none absolute left-2.5 size-3.5 text-muted-foreground" />
            <Input id={`${idp}-storage-search`} type="search" className="pl-8" disabled={readOnly}
              placeholder={t('storage.search')} value={query} maxLength={255}
              onChange={event => { setQuery(event.target.value); setFilesOffset(0) }} />
          </div>
          <Select value={fileId} disabled={readOnly} onValueChange={value => updateBinding({ source: 'file', file_id: value })}>
            <SelectTrigger id={`${idp}-storage-file`} aria-label={t('storage.chooseFile')} className="w-full">
              <SelectValue placeholder={t('storage.chooseFile')} />
            </SelectTrigger>
            <SelectContent emptyMessage={filesError || (files === null ? t('common.loading') : t(search ? 'storage.noMatches' : 'storage.noFiles'))}>
              {fileId && fileMissing && <SelectItem value={fileId} disabled>{t('storage.unavailableFile')}</SelectItem>}
              {fileOptions.map(item => <SelectItem key={item.id} value={item.id}>
                {item.name} ({fileSize(item.size, i18n.language)})
              </SelectItem>)}
            </SelectContent>
          </Select>
          {files?.next_offset != null && <Button type="button" variant="ghost" size="sm" disabled={readOnly}
            onClick={() => setFilesOffset(files.next_offset!)}>{t('storage.moreFiles')}</Button>}
          {resolvedFile && <p className="text-[11px] text-muted-foreground wrap-anywhere">
            {resolvedFile.name} · {resolvedFile.content_type} · {fileSize(resolvedFile.size, i18n.language)}
          </p>}
          {fileId && fileMissing && <Alert variant="warning"><AlertTriangle />
            <AlertDescription>{t('storage.unavailableFileHint')}</AlertDescription>
          </Alert>}
          {filesError && <Alert variant="destructive"><AlertDescription>{filesError}</AlertDescription></Alert>}
        </div> : <div className="grid gap-1.5">
          <Label htmlFor={`${idp}-storage-field`} className="text-xs">{t('storage.inputField')}</Label>
          <StateFieldPicker id={`${idp}-storage-field`} value={field} disabled={readOnly} types={['string']}
            options={stringFields} onChange={nextField => updateBinding({ source: 'input', field: nextField })} />
        </div>}
      </>}
    </div>}
  </div>
}
