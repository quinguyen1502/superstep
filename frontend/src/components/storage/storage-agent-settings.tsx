import { useTranslation } from 'react-i18next'
import { Checkbox } from '@/components/ui/checkbox'
import { Label } from '@/components/ui/label'
import type { AgentTool } from '@/lib/agent'
import {
  storageAgentOperations, useStorageEnabled, type StorageAgentOperation, type StorageGrantPermission,
} from '@/lib/storage'
import { StorageCollectionSelect, StorageGrantNotice, useStorageCollections, useStorageGrantCheck } from './storage-picker'

export function StorageAgentSettings({
  id, tool, wid, disabled, onChange,
}: {
  id: string
  tool: AgentTool
  wid?: string
  disabled?: boolean
  onChange: (patch: Partial<AgentTool>) => void
}) {
  const { t } = useTranslation()
  const storageEnabled = useStorageEnabled()
  const collectionId = tool.collection_id ?? ''
  const selected = (tool.operations?.length ? tool.operations : ['list_files', 'read_file']).filter(
    (op): op is StorageAgentOperation => (storageAgentOperations as readonly string[]).includes(op),
  )
  const ops = selected.length ? selected : (['list_files', 'read_file'] as StorageAgentOperation[])
  const reads = ops.includes('list_files') || ops.includes('read_file')
  const writes = ops.includes('write_file')
  const required: StorageGrantPermission = reads && writes ? 'read_write' : writes ? 'write' : 'read'

  const catalog = useStorageCollections(storageEnabled)
  const grant = useStorageGrantCheck(storageEnabled, collectionId, wid)
  const collectionUnavailable = !!collectionId && (
    !!catalog.error
    || (catalog.collections !== null && !catalog.collections.some(c => c.id === collectionId) && catalog.nextOffset === null)
  )

  function toggleOperation(operation: StorageAgentOperation, checked: boolean) {
    const next = storageAgentOperations.filter(op => op === operation ? checked : ops.includes(op))
    if (!next.length) return
    onChange({ operations: next })
  }

  return <div className="space-y-3">
    <StorageCollectionSelect id={`${id}-collection`} collectionId={collectionId}
      collections={catalog.collections} nextOffset={catalog.nextOffset} error={catalog.error}
      loadingMore={catalog.loadingMore} disabled={disabled}
      onSelect={nextId => onChange({ collection_id: nextId })}
      onLoadMore={() => void catalog.loadMore()} />
    {collectionId && !collectionUnavailable && <StorageGrantNotice
      collectionId={collectionId} wid={wid} required={required} status={grant.status} error={grant.error}
      disabled={disabled} onGranted={grant.refresh} />}
    <fieldset className="space-y-2">
      <legend className="mb-2 text-xs font-medium text-muted-foreground">{t('storage.agent.operations')}</legend>
      {storageAgentOperations.map(operation => <Label key={operation} className="gap-1.5 text-xs font-normal">
        <Checkbox checked={ops.includes(operation)} disabled={disabled || (ops.length === 1 && ops[0] === operation)}
          onCheckedChange={checked => toggleOperation(operation, checked === true)} />
        {t(`storage.node.operations.${operation}`)}
      </Label>)}
    </fieldset>
    <p className="text-[11px] text-muted-foreground">{t('storage.agent.hint')}</p>
  </div>
}
