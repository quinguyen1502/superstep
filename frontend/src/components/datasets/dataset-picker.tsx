import { useEffect, useState } from 'react'
import { AlertTriangle, ExternalLink } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { api } from '@/lib/api'
import { useMe } from "@/lib/rbac"
import { canManageDataset, datasetUrl, mergeDatasetGrant, type DatasetNodePermission, type DatasetPage, type DatasetSummary } from '@/lib/datasets'
import type { BindingLookup } from './use-dataset-node-binding'

export function DatasetPicker({ id, value, binding, disabled, onChange }: {
  id: string; value?: string; binding: BindingLookup | null; disabled?: boolean; onChange: (value: string) => void
}) {
  const { t } = useTranslation()
  const [catalog, setCatalog] = useState<DatasetPage<DatasetSummary> | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  useEffect(() => {
    let active = true
    api<DatasetPage<DatasetSummary>>(datasetUrl()).then(page => { if (active) setCatalog(page) })
      .catch(failure => { if (active) setError(failure.message) })
    return () => { active = false }
  }, [])
  async function more() {
    if (catalog?.next_offset == null || loading) return
    setLoading(true)
    setError('')
    try {
      const next = await api<DatasetPage<DatasetSummary>>(`${datasetUrl()}?offset=${catalog.next_offset}`)
      setCatalog({ ...next, items: [...catalog.items, ...next.items] })
    } catch (failure) { setError((failure as Error).message) }
    finally { setLoading(false) }
  }
  const orphaned = value && !catalog?.items.some(item => item.id === value)
  return <div className="space-y-1.5">
    <Label htmlFor={id}>{t('datasetNode.dataset')}</Label>
    <Select value={value || ''} onValueChange={onChange} disabled={disabled}>
      <SelectTrigger id={id} className="w-full"><SelectValue placeholder={t('datasetNode.chooseDataset')} /></SelectTrigger>
      <SelectContent emptyMessage={error || (catalog === null ? t('common.loading') : t('dataset.noDatasets'))}>
        {orphaned && <SelectItem value={value!} disabled={!binding?.dataset}>{binding?.dataset?.name ?? t('datasetNode.unavailable')}</SelectItem>}
        {catalog?.items.map(item => <SelectItem key={item.id} value={item.id}>{item.name}</SelectItem>)}
      </SelectContent>
    </Select>
    {catalog?.next_offset != null && <Button variant="ghost" size="sm" disabled={loading} onClick={() => void more()}>{t('dataset.moreDatasets')}</Button>}
    {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
  </div>
}

export function DatasetBindingNotice({ value, binding, permission, disabled }: {
  value?: string; binding: BindingLookup | null; permission: DatasetNodePermission | 'read_write'; disabled?: boolean
}) {
  const { t } = useTranslation()
  const me = useMe()
  const [granting, setGranting] = useState(false)
  const [actionError, setActionError] = useState('')
  useEffect(() => { setActionError('') }, [binding?.id, binding?.workflowId, permission])

  const missingGrant = binding?.permission !== undefined && (permission === 'delete'
    ? !binding.allowDelete
    : binding.permission !== 'read_write' && binding.permission !== permission)
  const canGrant = !!(missingGrant && binding?.dataset && binding.workflowId && canManageDataset(me, binding.dataset))
  const nextGrant = mergeDatasetGrant(binding?.permission, binding?.allowDelete, permission)

  async function grantInline() {
    if (!binding?.dataset || !binding.workflowId || granting) return
    setGranting(true)
    setActionError('')
    try {
      await api(`${datasetUrl(binding.dataset.id)}/access/grants/${encodeURIComponent(binding.workflowId)}`, {
        method: 'PUT',
        json: nextGrant,
      })
      binding.reload?.()
    } catch (failure) {
      setActionError(failure instanceof Error ? failure.message : t('errors.INTERNAL_ERROR'))
    } finally {
      setGranting(false)
    }
  }

  return <>
    {!value && <Alert variant="warning"><AlertTriangle /><AlertDescription>{t('datasetNode.rebind')}</AlertDescription></Alert>}
    {binding?.error && <Alert variant="destructive"><AlertDescription>{binding.error} {t('datasetNode.rebind')}</AlertDescription></Alert>}
    {binding?.dataset && !binding.workflowId && <p className="text-xs text-muted-foreground">{t('datasetNode.saveForGrant')}</p>}
    {binding?.grantError && <Alert variant="warning"><AlertTriangle /><AlertDescription>{binding.grantError}</AlertDescription></Alert>}
    {missingGrant && <Alert variant="warning"><AlertTriangle /><AlertDescription className="space-y-2">
      <p>{t(`datasetNode.grantMissing.${permission}`)}</p>
      {canGrant && binding?.dataset && binding.workflowId && <div className="flex flex-wrap items-center gap-2">
        <Button type="button" size="sm" disabled={disabled || granting} onClick={() => void grantInline()}>
          {t(`datasetNode.grantNow.${permission === 'delete' ? 'delete' : nextGrant.permission}`)}
        </Button>
        <Button variant="outline" size="sm" asChild>
          <Link to={`/datasets/${encodeURIComponent(binding.dataset.id)}?tab=access&workflow=${encodeURIComponent(binding.workflowId)}`}
            target="_blank" rel="noopener">{t('datasetNode.grantShortcut')}</Link>
        </Button>
      </div>}
      {actionError && <p role="alert" className="text-xs text-destructive">{actionError}</p>}
    </AlertDescription></Alert>}
    {binding?.dataset && <Button variant="outline" size="sm" asChild>
      <Link to={`/datasets/${encodeURIComponent(binding.dataset.id)}`} target="_blank" rel="noopener"><ExternalLink />{t('datasetNode.openDataset')}</Link>
    </Button>}
  </>
}
