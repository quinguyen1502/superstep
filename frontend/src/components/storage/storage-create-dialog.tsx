import { useId, useState } from 'react'
import { Loader2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Dialog, DialogBody, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { api } from '@/lib/api'
import { type Team } from '@/lib/rbac'
import { collectionsUrl, storageAccessLost, type StorageCollection } from '@/lib/storage'

export function StorageCreateDialog({ teams, teamsError, onClose, onCreated, onAccessChanged }: {
  teams: Team[] | null
  teamsError: string
  onClose: () => void
  onCreated: (collection: StorageCollection) => void
  onAccessChanged: () => void
}) {
  const { t } = useTranslation()
  const id = useId()
  const [name, setName] = useState('')
  const [scope, setScope] = useState('personal')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function create() {
    setBusy(true)
    setError('')
    try {
      const collection = await api<StorageCollection>(collectionsUrl, {
        method: 'POST',
        json: { name: name.trim(), team_id: scope === 'personal' ? null : scope },
      })
      onCreated(collection)
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : t('errors.INTERNAL_ERROR'))
      if (storageAccessLost(failure)) {
        setScope('personal')
        onAccessChanged()
      }
    } finally {
      setBusy(false)
    }
  }

  return <Dialog open onOpenChange={open => { if (!open && !busy) onClose() }}>
    <DialogContent className="flex max-h-[calc(100dvh-2rem)] flex-col sm:max-w-md">
      <DialogHeader>
        <DialogTitle>{t('storage.createCollection')}</DialogTitle>
        <DialogDescription>{t('storage.createDescription')}</DialogDescription>
      </DialogHeader>
      <form className="flex min-h-0 flex-col gap-3" onSubmit={event => {
        event.preventDefault()
        if (name.trim() && !busy) void create()
      }}>
        <DialogBody className="space-y-4">
          <div className="space-y-2">
            <Label htmlFor={`${id}-name`}>{t('storage.collectionName')}</Label>
            <Input id={`${id}-name`} value={name} onChange={event => setName(event.target.value)} required maxLength={120} disabled={busy} />
          </div>
          <div className="space-y-2">
            <Label htmlFor={`${id}-scope`}>{t('storage.scope')}</Label>
            <Select value={scope} onValueChange={setScope} disabled={busy}>
              <SelectTrigger id={`${id}-scope`} className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="personal">{t('dataset.personal')}</SelectItem>
                {teams?.filter(team => team.mine).map(team => <SelectItem key={team.id} value={team.id}>{team.name}</SelectItem>)}
              </SelectContent>
            </Select>
            {!teams && <p role="status" className="text-sm text-muted-foreground">{teamsError || t('storage.loadingTeams')}</p>}
          </div>
          {error && <Alert variant="destructive"><AlertDescription>{error}</AlertDescription></Alert>}
        </DialogBody>
        <DialogFooter>
          <Button type="button" variant="outline" disabled={busy} onClick={onClose}>{t('common.cancel')}</Button>
          <Button type="submit" disabled={busy || !name.trim()}>
            {busy && <Loader2 className="animate-spin" />}{t('storage.createCollection')}
          </Button>
        </DialogFooter>
      </form>
    </DialogContent>
  </Dialog>
}
