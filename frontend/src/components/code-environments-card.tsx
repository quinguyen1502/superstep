import { useEffect, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { AlertCircle, Box, Plus } from 'lucide-react'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card'
import { Dialog, DialogBody, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { Textarea } from '@/components/ui/textarea'
import { buildCodeEnvironment, loadCodeEnvironments, type CodeEnvironment } from '@/lib/code-environments'
import type { CodeLanguageId } from '@/lib/code-mode'
import { errorText } from '@/lib/i18n'

const badge = { building: 'warning', ready: 'success', failed: 'destructive' } as const

export function CodeEnvironmentsCard() {
  const { t } = useTranslation()
  const [catalog, setCatalog] = useState<Awaited<ReturnType<typeof loadCodeEnvironments>>>()
  const [error, setError] = useState('')
  const [formError, setFormError] = useState('')
  const [open, setOpen] = useState(false)
  const [saving, setSaving] = useState(false)
  const [name, setName] = useState('')
  const [language, setLanguage] = useState<CodeLanguageId>('python')
  const [packages, setPackages] = useState('')
  const building = catalog?.items.some(item => item.status === 'building')
  useEffect(() => {
    let active = true
    const refresh = () => void loadCodeEnvironments(true).then(value => {
      if (active) { setCatalog(value); setError('') }
    }, e => {
      if (active) setError(errorText(e))
    })
    refresh()
    const timer = building ? window.setInterval(refresh, 2000) : undefined
    return () => { active = false; window.clearInterval(timer) }
  }, [building])

  function edit(item?: CodeEnvironment) {
    setName(item?.name ?? '')
    setLanguage(item?.language ?? catalog?.languages[0] ?? 'python')
    setPackages(item?.packages.join('\n') ?? '')
    setFormError('')
    setOpen(true)
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setSaving(true)
    setFormError('')
    try {
      const item = await buildCodeEnvironment({ name, language, packages: packages.split(/\r?\n/).map(p => p.trim()).filter(Boolean) })
      setCatalog(prev => prev && ({ ...prev, items: [item, ...prev.items] }))
      setOpen(false)
    } catch (e) {
      setFormError(errorText(e instanceof Error ? e : {}))
    } finally {
      setSaving(false)
    }
  }

  return <Card id="code-environments-card">
    <CardHeader className="flex flex-wrap items-center justify-between gap-3">
      <div className="space-y-1">
        <CardTitle>{t('codeEnvironments.title')}</CardTitle>
        <CardDescription>{t('codeEnvironments.description')}</CardDescription>
      </div>
      {catalog?.enabled && <Button type="button" onClick={() => edit()} disabled={building || !catalog.languages.length}><Plus />{t('codeEnvironments.build')}</Button>}
    </CardHeader>
    <CardContent className="space-y-3" aria-live="polite">
      {error && <Alert variant="destructive"><AlertCircle /><AlertDescription>{error}</AlertDescription></Alert>}
      {!catalog && !error && <p className="text-sm text-muted-foreground">{t('codeEnvironments.loading')}</p>}
      {catalog && !catalog.enabled && <p className="text-sm text-muted-foreground">{t('codeEnvironments.off')}</p>}
      {catalog?.enabled && !catalog.items.length && <p className="text-sm text-muted-foreground">{t('codeEnvironments.empty')}</p>}
      {catalog?.items.map(item => <div key={item.id} data-testid="code-environment-version" className="space-y-2 rounded-md border p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex min-w-0 flex-wrap items-center gap-2">
            <Box className="size-4 text-muted-foreground" />
            <span className="break-all text-sm font-medium">{t('codeEnvironments.version', item)}</span>
            <span className="text-sm text-muted-foreground">{t(`code.languages.${item.language}`)}</span>
            <Badge variant={badge[item.status]}>{t(`codeEnvironments.${item.status}`)}</Badge>
          </div>
          <Button type="button" variant="outline" size="sm" onClick={() => edit(item)} disabled={building || !catalog.languages.includes(item.language)}>
            {t('codeEnvironments.editVersion')}
          </Button>
        </div>
        <ul className="flex flex-wrap gap-1">{item.packages.map(pkg => <li key={pkg}><Badge variant="outline" className="font-mono">{pkg}</Badge></li>)}</ul>
        {item.status === 'failed' && <Alert variant="destructive">
          <AlertCircle /><AlertDescription className="max-h-40 overflow-auto break-words whitespace-pre-wrap">
            {item.error || t('codeEnvironments.interrupted')}
          </AlertDescription>
        </Alert>}
      </div>)}
    </CardContent>
    <Dialog open={open} onOpenChange={value => { if (!saving) setOpen(value) }}>
      <DialogContent className="flex max-h-[calc(100dvh-2rem)] flex-col sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{t('codeEnvironments.build')}</DialogTitle>
          <DialogDescription>{t('codeEnvironments.description')}</DialogDescription>
        </DialogHeader>
        <form id="code-environment-build" className="contents" onSubmit={submit}>
          <DialogBody className="space-y-4">
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="space-y-2"><Label htmlFor="code-environment-name">{t('codeEnvironments.name')}</Label>
                <Input id="code-environment-name" required maxLength={64} value={name} onChange={e => setName(e.target.value)} disabled={saving} />
              </div>
              <div className="space-y-2"><Label htmlFor="code-environment-language">{t('codeEnvironments.language')}</Label>
                <Select value={language} onValueChange={v => setLanguage(v as CodeLanguageId)} disabled={saving}>
                  <SelectTrigger id="code-environment-language" className="w-full"><SelectValue /></SelectTrigger>
                  <SelectContent>{catalog?.languages.map(value => <SelectItem value={value} key={value}>{t(`code.languages.${value}`)}</SelectItem>)}</SelectContent>
                </Select>
              </div>
            </div>
            <div className="space-y-2"><Label htmlFor="code-environment-packages">{t('codeEnvironments.packages')}</Label>
              <Textarea id="code-environment-packages" required rows={5} value={packages} onChange={e => setPackages(e.target.value)}
                disabled={saving} className="font-mono" aria-describedby="code-environment-packages-help" />
              <p className="text-xs text-muted-foreground" id="code-environment-packages-help">{t(language === 'python' ? 'codeEnvironments.pythonHelp' : 'codeEnvironments.typescriptHelp')}</p>
            </div>
            {formError && <Alert variant="destructive"><AlertCircle /><AlertDescription>{formError}</AlertDescription></Alert>}
          </DialogBody>
        </form>
        <DialogFooter><Button type="submit" form="code-environment-build" disabled={saving || !name.trim() || !packages.trim()}>
          {t('codeEnvironments.build')}
        </Button></DialogFooter>
      </DialogContent>
    </Dialog>
  </Card>
}
