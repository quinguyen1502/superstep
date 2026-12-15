import { AlertTriangle } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { StateFieldPicker } from '@/components/state-field-action'
import { TemplateEditor, type TemplateField } from '@/components/template-editor'
import {
  storageNodeOperations, type StorageFileSource, type StorageGrantPermission, type StorageNodeOperation,
} from '@/lib/storage'
import {
  StorageCollectionSelect, StorageFilePicker, StorageGrantNotice, useStorageCollections, useStorageGrantCheck,
} from './storage-picker'

export function isStorageNodeValid(data: Record<string, any>, fields: TemplateField[]): boolean {
  const cid = typeof data.collection_id === 'string' ? data.collection_id.trim() : ''
  if (!cid) return false
  const op = (data.operation || 'read_file') as StorageNodeOperation
  if (op === 'write_file') {
    return typeof data.filename === 'string' && !!data.filename.trim()
  }
  if (op === 'list_files') {
    const limit = data.limit ?? 20
    return typeof limit === 'number' && Number.isInteger(limit) && limit >= 1 && limit <= 50
  }
  const source: StorageFileSource = data.source === 'input' ? 'input' : 'file'
  if (source === 'file') return typeof data.file_id === 'string' && !!data.file_id.trim()
  const field = typeof data.field === 'string' ? data.field.trim() : ''
  if (!field) return false
  return !fields.length || fields.some(f => f.name === field && f.type === 'string')
}

export function StorageNodeSettings({
  wid, data, fields, readOnly, storageEnabled, onChange,
}: {
  wid?: string
  data: Record<string, any>
  fields: TemplateField[]
  readOnly?: boolean
  storageEnabled: boolean
  onChange: (patch: Record<string, unknown>) => void
}) {
  const { t } = useTranslation()
  const collectionId = typeof data.collection_id === 'string' ? data.collection_id : ''
  const operation = (storageNodeOperations.includes(data.operation) ? data.operation : 'read_file') as StorageNodeOperation
  const source: StorageFileSource = data.source === 'input' ? 'input' : 'file'
  const fileId = typeof data.file_id === 'string' ? data.file_id : ''
  const field = typeof data.field === 'string' ? data.field : ''
  const stringFields = [...new Set([...(field ? [field] : []), ...fields.filter(f => f.type === 'string').map(f => f.name)])]
  const requiredPermission: StorageGrantPermission = operation === 'write_file' ? 'write' : 'read'

  const catalog = useStorageCollections(storageEnabled)
  const grant = useStorageGrantCheck(storageEnabled, collectionId, wid)
  const collectionUnavailable = !!collectionId && (
    !!catalog.error
    || (catalog.collections !== null && !catalog.collections.some(c => c.id === collectionId) && catalog.nextOffset === null)
  )

  if (!storageEnabled) {
    return <Alert variant="warning"><AlertTriangle /><AlertDescription>{t('errors.STORAGE_DISABLED')}</AlertDescription></Alert>
  }

  return <div className="space-y-3" id="storage-node-settings">
    <StorageCollectionSelect id="storage-node-collection" collectionId={collectionId}
      collections={catalog.collections} nextOffset={catalog.nextOffset} error={catalog.error}
      loadingMore={catalog.loadingMore} disabled={readOnly}
      onSelect={value => onChange({ collection_id: value, ...(operation === 'read_file' && source === 'file' ? { file_id: '' } : {}) })}
      onLoadMore={() => void catalog.loadMore()} />

    <div className="space-y-1.5">
      <Label htmlFor="storage-node-operation" className="text-xs">{t('storage.node.operation')}</Label>
      <Select value={operation} disabled={readOnly} onValueChange={value => {
        const nextOp = value as StorageNodeOperation
        if (nextOp === 'read_file') {
          onChange({ operation: nextOp, source: data.source === 'input' ? 'input' : 'file', file_id: data.file_id ?? '', field: data.field ?? '' })
        } else if (nextOp === 'write_file') {
          onChange({ operation: nextOp, filename: data.filename ?? '', content: data.content ?? '' })
        } else {
          onChange({ operation: nextOp, query: data.query ?? '', limit: data.limit ?? 20 })
        }
      }}>
        <SelectTrigger id="storage-node-operation" className="w-full"><SelectValue /></SelectTrigger>
        <SelectContent>{storageNodeOperations.map(op =>
          <SelectItem key={op} value={op}>{t(`storage.node.operations.${op}`)}</SelectItem>)}</SelectContent>
      </Select>
    </div>

    {collectionId && !collectionUnavailable && <StorageGrantNotice
      collectionId={collectionId} wid={wid} required={requiredPermission} status={grant.status} error={grant.error}
      disabled={readOnly} onGranted={grant.refresh} />}

    {collectionId && operation === 'read_file' && <>
      <div className="space-y-1.5">
        <Label htmlFor="storage-node-source" className="text-xs">{t('storage.sourceMode')}</Label>
        <Select value={source} disabled={readOnly} onValueChange={value => {
          const nextSource = value as StorageFileSource
          onChange(nextSource === 'input'
            ? { source: 'input', field: field || stringFields[0] || '' }
            : { source: 'file', file_id: fileId })
        }}>
          <SelectTrigger id="storage-node-source" className="w-full"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="file">{t('storage.sourceFile')}</SelectItem>
            <SelectItem value="input">{t('storage.sourceInput')}</SelectItem>
          </SelectContent>
        </Select>
      </div>
      {source === 'file'
        ? <StorageFilePicker idp="storage-node" collectionId={collectionId} fileId={fileId}
            disabled={readOnly} active={storageEnabled} onSelect={nextFile => onChange({ source: 'file', file_id: nextFile })} />
        : <div className="space-y-1.5">
            <Label htmlFor="storage-node-field" className="text-xs">{t('storage.inputField')}</Label>
            <StateFieldPicker id="storage-node-field" value={field} disabled={readOnly} types={['string']}
              options={stringFields} onChange={nextField => onChange({ source: 'input', field: nextField })} />
          </div>}
    </>}

    {operation === 'write_file' && <>
      <div className="space-y-1.5">
        <Label htmlFor="storage-node-filename" className="text-xs">{t('storage.node.filename')}</Label>
        <TemplateEditor id="storage-node-filename" singleLine fields={fields} readOnly={readOnly}
          placeholder={t('storage.node.filenamePlaceholder')} value={String(data.filename ?? '')}
          onChange={filename => onChange({ filename })} />
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="storage-node-content" className="text-xs">{t('storage.node.content')}</Label>
        <TemplateEditor id="storage-node-content" rows={5} fields={fields} readOnly={readOnly}
          placeholder={t('template.placeholder', { open: '{{' })}
          value={typeof data.content === 'string' ? data.content : JSON.stringify(data.content ?? '', null, 2)}
          onChange={content => onChange({ content })} />
        <p className="text-[11px] text-muted-foreground">{t('storage.node.writeHint')}</p>
      </div>
    </>}

    {operation === 'list_files' && <>
      <div className="space-y-1.5">
        <Label htmlFor="storage-node-query" className="text-xs">{t('storage.node.query')}</Label>
        <TemplateEditor id="storage-node-query" singleLine fields={fields} readOnly={readOnly}
          placeholder={t('storage.search')} value={String(data.query ?? '')}
          onChange={query => onChange({ query })} />
      </div>
      <div className="space-y-1.5">
        <Label htmlFor="storage-node-limit" className="text-xs">{t('storage.node.limit')}</Label>
        <Input id="storage-node-limit" type="number" min={1} max={50} disabled={readOnly} value={data.limit ?? 20}
          onChange={event => onChange({ limit: Math.max(1, Math.min(50, Math.round(Number(event.target.value)) || 20)) })} />
      </div>
    </>}
  </div>
}
