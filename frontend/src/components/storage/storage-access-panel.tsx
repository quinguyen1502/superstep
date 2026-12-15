import { useCallback, useEffect, useId, useState, type FormEvent } from 'react'
import { Trash2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { useConfirmDelete } from '@/components/use-confirm-delete'
import { api } from '@/lib/api'
import { fmtDate } from '@/lib/i18n'
import {
  collectionAccessUrl, collectionGrantUrl, storageAccessLost, storageGrantPermissions,
  type StorageAccess, type StorageGrantPermission,
} from '@/lib/storage'
import { StorageTokensPanel } from './storage-tokens-panel'

export function StorageAccessPanel({ collectionId, workflow, onAccessLost }: {
  collectionId: string
  workflow?: string
  onAccessLost: (error: Error) => void
}) {
  const { t } = useTranslation()
  const id = useId()
  const confirm = useConfirmDelete('storage-grant')
  const [access, setAccess] = useState<StorageAccess | null>(null)
  const [workflowId, setWorkflowId] = useState('')
  const [permission, setPermission] = useState<StorageGrantPermission>('read')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  const load = useCallback(async () => {
    const next = await api<StorageAccess>(collectionAccessUrl(collectionId))
    setAccess(next)
  }, [collectionId])

  useEffect(() => {
    setError('')
    void load().catch((failure: Error) => {
      if (storageAccessLost(failure)) {
        setAccess(null)
        confirm.close()
        onAccessLost(failure)
        return
      }
      setError(failure.message)
    })
  }, [load, onAccessLost])

  useEffect(() => {
    if (!workflow || !access?.workflows.some(item => item.id === workflow)) return
    setWorkflowId(workflow)
  }, [access, workflow])

  async function submitGrant(event: FormEvent) {
    event.preventDefault()
    if (!workflowId || busy) return
    setBusy(true)
    setError('')
    try {
      await api(collectionGrantUrl(collectionId, workflowId), {
        method: 'PUT',
        json: { permission },
      })
      setWorkflowId('')
      await load()
    } catch (failure) {
      if (failure instanceof Error && storageAccessLost(failure)) {
        setAccess(null)
        confirm.close()
        onAccessLost(failure)
        return
      }
      setError(failure instanceof Error ? failure.message : t('errors.INTERNAL_ERROR'))
    } finally {
      setBusy(false)
    }
  }

  function askRevoke(workflowIdToRevoke: string, name: string) {
    confirm.ask({
      name,
      title: t('storage.revokeGrant'),
      description: t('storage.revokeGrantDescription'),
      onConfirm: async () => {
        try {
          await api(collectionGrantUrl(collectionId, workflowIdToRevoke), { method: 'DELETE' })
          await load()
        } catch (failure) {
          if (failure instanceof Error && storageAccessLost(failure)) {
            setAccess(null)
            confirm.close()
            onAccessLost(failure)
            return
          }
          throw failure
        }
      },
    })
  }

  return <div className="space-y-6">
    <section className="max-w-2xl space-y-4" aria-label={t('storage.workflowGrants')}>
    {!access && !error && <p role="status" className="text-sm text-muted-foreground">{t('common.loading')}</p>}
    {access && <>
      <div className="space-y-2">
        <h3 className="font-medium">{t('storage.workflowGrants')}</h3>
        <p className="text-xs text-muted-foreground">{t('storage.workflowGrantsHelp')}</p>
        {!access.grants.length && <p className="text-sm text-muted-foreground">{t('storage.noWorkflowGrants')}</p>}
        {access.grants.map(item => {
          const label = item.workflow_name ?? item.workflow_id
          const permKey = item.permission === 'write'
            ? 'storage.writeOnlyGrant'
            : item.permission === 'read_write'
              ? 'storage.readWriteGrant'
              : 'storage.readOnlyGrant'
          return <div key={item.workflow_id} className="flex items-center justify-between gap-2 rounded-md border p-2.5">
            <div className="min-w-0">
              <p className="wrap-anywhere font-medium">{label}</p>
              <p className="text-xs text-muted-foreground">{t(permKey)} · {fmtDate(item.created)}</p>
            </div>
            <Button variant="ghost" size="icon-sm" className="text-destructive"
              aria-label={t('storage.revokeGrantNamed', { name: label })} disabled={busy}
              onClick={() => askRevoke(item.workflow_id, label)}><Trash2 /></Button>
          </div>
        })}
      </div>
      <form className="flex flex-col gap-2 sm:flex-row sm:items-end" onSubmit={submitGrant}>
        <div className="flex min-w-0 flex-1 flex-col gap-1.5">
          <Label htmlFor={`${id}-workflow`}>{t('dataset.accessWorkflow')}</Label>
          <Select disabled={busy || !access.workflows.length} value={workflowId} onValueChange={setWorkflowId}>
            <SelectTrigger id={`${id}-workflow`} className="w-full">
              <SelectValue placeholder={t('dataset.accessChooseWorkflow')} />
            </SelectTrigger>
            <SelectContent>
              {access.workflows.map(item => <SelectItem key={item.id} value={item.id}>{item.name ?? item.id}</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
        <div className="flex flex-col gap-1.5 sm:w-44">
          <Label htmlFor={`${id}-permission`}>{t('storage.permissionLabel')}</Label>
          <Select disabled={busy} value={permission} onValueChange={v => setPermission(v as StorageGrantPermission)}>
            <SelectTrigger id={`${id}-permission`} className="w-full">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {storageGrantPermissions.map(level => <SelectItem key={level} value={level}>
                {t(`storage.permissions.${level}`)}
              </SelectItem>)}
            </SelectContent>
          </Select>
        </div>
        <Button type="submit" disabled={busy || !workflowId}>
          {permission === 'write'
            ? t('storage.grantWriteAccess')
            : permission === 'read_write'
              ? t('storage.grantReadWriteAccess')
              : t('storage.grantAccess')}
        </Button>
      </form>
      {!access.workflows.length && <p className="text-xs text-muted-foreground">{t('storage.noEligibleWorkflow')}</p>}
    </>}
    {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
    {confirm.dialog}
  </section>
  <StorageTokensPanel collectionId={collectionId} onAccessLost={onAccessLost} />
  </div>
}
