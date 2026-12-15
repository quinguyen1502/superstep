import { AlertTriangle } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Switch } from '@/components/ui/switch'
import { StateFieldPicker } from '@/components/state-field-action'
import type { TemplateField } from '@/components/template-editor'
import type { StorageFileBinding, StorageFileSource } from '@/lib/storage'
import {
  StorageCollectionSelect, StorageFilePicker, StorageGrantNotice, useStorageCollections, useStorageGrantCheck,
} from './storage-picker'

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
  const { t } = useTranslation()
  const binding = d.storage_file && typeof d.storage_file === 'object' ? (d.storage_file as Partial<StorageFileBinding>) : null
  const enabled = d.storage_file != null
  const collectionId = typeof binding?.collection_id === 'string' ? binding.collection_id : ''
  const source: StorageFileSource = binding?.source === 'input' ? 'input' : 'file'
  const fileId = typeof binding?.file_id === 'string' ? binding.file_id : ''
  const field = typeof binding?.field === 'string' ? binding.field : ''

  const active = enabled && storageEnabled
  const catalog = useStorageCollections(active)
  const grant = useStorageGrantCheck(active, collectionId, wid)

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
    !!catalog.error
    || (catalog.collections !== null && !catalog.collections.some(c => c.id === collectionId) && catalog.nextOffset === null)
  )
  const stringFields = [...new Set([...(field ? [field] : []), ...fields.filter(f => f.type === 'string').map(f => f.name)])]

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

    {active && <div className="grid gap-2.5 rounded-md border p-2.5">
      <StorageCollectionSelect id={`${idp}-storage-collection`} collectionId={collectionId}
        collections={catalog.collections} nextOffset={catalog.nextOffset} error={catalog.error}
        loadingMore={catalog.loadingMore} disabled={readOnly}
        onSelect={value => updateBinding({ collection_id: value, file_id: '' })}
        onLoadMore={() => void catalog.loadMore()} />

      {collectionId && !collectionUnavailable && <>
        <StorageGrantNotice
          collectionId={collectionId} wid={wid} required="read" status={grant.status} error={grant.error}
          disabled={readOnly} onGranted={grant.refresh} />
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
        {source === 'file'
          ? <StorageFilePicker idp={`${idp}-storage`} collectionId={collectionId} fileId={fileId}
              disabled={readOnly} active={active} onSelect={nextFile => updateBinding({ source: 'file', file_id: nextFile })} />
          : <div className="grid gap-1.5">
              <Label htmlFor={`${idp}-storage-field`} className="text-xs">{t('storage.inputField')}</Label>
              <StateFieldPicker id={`${idp}-storage-field`} value={field} disabled={readOnly} types={['string']}
                options={stringFields} onChange={nextField => updateBinding({ source: 'input', field: nextField })} />
            </div>}
      </>}
    </div>}
  </div>
}
