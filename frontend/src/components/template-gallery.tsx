/** "New workflow" gallery: blank canvas, search/scope/category filters, built-in / personal / org templates, and import/export. */
import { useMemo, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router-dom'
import { AlertCircle, Download, FilePlus2, FlaskConical, Loader2, Search, SearchX, Trash2, Upload, X } from 'lucide-react'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Badge } from '@/components/ui/badge'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Dialog, DialogBody, DialogContent, DialogDescription, DialogHeader, DialogTitle } from '@/components/ui/dialog'
import { useConfirmDelete } from '@/components/use-confirm-delete'
import { TemplatePreview } from '@/components/template-preview'
import { api } from '@/lib/api'
import type { Issue } from '@/lib/i18n'
import {
  download, filterTemplates, readTemplateFile, TEMPLATE_CATEGORIES, TEMPLATE_SCOPES,
  type Template, type TemplateCategoryFilter, type TemplateScopeFilter,
} from '@/lib/templates'
import { useLoadWhen } from '@/lib/use-when'

type Props = { open: boolean; onOpenChange: (v: boolean) => void; onBlank: () => Promise<void> | void }

const CATEGORY_FILTERS: readonly TemplateCategoryFilter[] = ['all', ...TEMPLATE_CATEGORIES]

export function TemplateGallery({ open, onOpenChange, onBlank }: Props) {
  const { t } = useTranslation(); const nav = useNavigate()
  const [items, setItems] = useState<Template[] | null>(null)
  const [err, setErr] = useState(''); const [busy, setBusy] = useState<string | null>(null)
  const [query, setQuery] = useState('')
  const [scopeFilter, setScopeFilter] = useState<TemplateScopeFilter>('all')
  const [categoryFilter, setCategoryFilter] = useState<TemplateCategoryFilter>('all')
  const file = useRef<HTMLInputElement>(null)
  const confirmDel = useConfirmDelete()
  const load = () => api<Template[]>('/api/templates').then(setItems).catch(e => setErr(e.message))
  useLoadWhen(open, () => {
    setErr(''); setQuery(''); setScopeFilter('all'); setCategoryFilter('all')
    load()
  })

  const run = async (key: string, f: () => Promise<void>) => {
    setBusy(key); setErr('')
    try { await f() } catch (e: any) { setErr(e.message === 'invalid-json' ? t('templates.invalidJson') : e.message) } finally { setBusy(null) }
  }
  const use = (tp: Template) => run(tp.id, async () => {
    const r = await api<{ id: string; errors?: string[]; issues?: Issue[] }>(`/api/templates/${tp.id}/use`, { method: 'POST', json: {} })
    nav(`/workflows/${r.id}`, { state: { errors: r.errors ?? [], issues: r.issues } })  // the editor lists what the new workflow still needs
  })
  const exp = (tp: Template) => run(`x-${tp.id}`, async () => download(tp.name, await api(`/api/templates/${tp.id}/export`)))
  const imp = (f?: File) => f && run('import', async () => { await api('/api/templates/import', { method: 'POST', json: { file: await readTemplateFile(f) } }); await load() })
  // built-ins show their name and description in the UI language; saved and imported ones keep their author's text
  const text = (tp: Template) => tp.scope === 'builtin'
    ? { name: t(`templates.builtin.${tp.id}.name`, { defaultValue: tp.name }), description: t(`templates.builtin.${tp.id}.description`, { defaultValue: tp.description }) }
    : { name: tp.name, description: tp.description }
  const del = (tp: Template) => confirmDel.ask({ title: t('templates.deleteTitle'), name: tp.name, description: t('templates.deleteBody', { name: tp.name }),
    onConfirm: async () => { await api(`/api/templates/${tp.id}`, { method: 'DELETE' }); await load() } })

  const hasFilter = query.trim().length > 0 || scopeFilter !== 'all' || categoryFilter !== 'all'
  const clearFilters = () => { setQuery(''); setScopeFilter('all'); setCategoryFilter('all') }
  const filtered = useMemo(() => (
    items === null
      ? null
      : filterTemplates(items, { query, scope: scopeFilter, category: categoryFilter }, text, r => t(`templates.requires.${r}`, { defaultValue: r }))
  ), [items, query, scopeFilter, categoryFilter, t])

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent id="template-gallery" className="flex max-h-[85dvh] flex-col overflow-hidden sm:max-w-4xl">
        <DialogHeader>
          <DialogTitle>{t('templates.title')}</DialogTitle>
          <DialogDescription>{t('templates.subtitle')}</DialogDescription>
        </DialogHeader>
        <DialogBody className="space-y-4">
        <div className="space-y-2">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
            <div className="relative min-w-0 flex-1">
              <Search className="pointer-events-none absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
              <Input
                id="tpl-search"
                aria-label={t('templates.searchPlaceholder')}
                className="w-full pl-8 pr-8"
                placeholder={t('templates.searchPlaceholder')}
                value={query}
                onChange={e => setQuery(e.target.value)}
                onKeyDown={e => e.key === 'Escape' && query && (e.stopPropagation(), setQuery(''))}
              />
              {query && (
                <Button
                  type="button"
                  variant="ghost"
                  size="icon-sm"
                  id="tpl-search-clear"
                  aria-label={t('templates.clearSearch')}
                  className="absolute right-0.5 top-0.5 text-muted-foreground"
                  onClick={() => setQuery('')}
                >
                  <X />
                </Button>
              )}
            </div>
            <input ref={file} id="tpl-import-file" type="file" accept=".json,application/json" className="hidden" onChange={e => { imp(e.target.files?.[0]); e.target.value = '' }} />
            <Button variant="outline" id="tpl-import" className="shrink-0" disabled={busy === 'import'} onClick={() => file.current?.click()}>
              {busy === 'import' ? <Loader2 className="animate-spin" /> : <Upload />}{t('templates.import')}</Button>
          </div>
          <div className="flex flex-col gap-1.5">
            <div className="flex flex-wrap items-center gap-1" role="group" aria-label={t('templates.visibility')}>
              {TEMPLATE_SCOPES.map(s => (
                <Button key={s} type="button" variant={scopeFilter === s ? 'secondary' : 'ghost'} size="sm"
                  data-testid={`tpl-scope-${s}`} onClick={() => setScopeFilter(s)}>
                  {t(`templates.scope.${s}`)}
                </Button>
              ))}
            </div>
            <div className="flex flex-wrap items-center gap-1" role="group" aria-label={t('templates.category.all')}>
              {CATEGORY_FILTERS.map(c => (
                <Button key={c} type="button" variant={categoryFilter === c ? 'secondary' : 'ghost'} size="sm"
                  data-testid={`tpl-cat-${c}`} onClick={() => setCategoryFilter(c)}>
                  {t(`templates.category.${c}`)}
                </Button>
              ))}
            </div>
          </div>
        </div>
        {err && <Alert variant="destructive" id="tpl-error"><AlertCircle /><AlertDescription>{err}</AlertDescription></Alert>}
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {!hasFilter && (
            <button type="button" id="tpl-blank" disabled={!!busy} onClick={() => run('blank', async () => { await onBlank() })}
              className="flex flex-col items-center justify-center gap-2 rounded-lg border border-dashed p-4 text-sm text-muted-foreground hover:bg-accent hover:text-accent-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring min-h-40">
              {busy === 'blank' ? <Loader2 className="animate-spin" /> : <FilePlus2 className="size-6" />}
              <span className="font-medium text-foreground">{t('templates.blank')}</span><span>{t('templates.blankHint')}</span>
            </button>
          )}
          {filtered === null && !err && Array.from({ length: 3 }, (_, i) => <Skeleton key={i} className="min-h-40" aria-busy={i === 0 || undefined} />)}
          {filtered !== null && filtered.length === 0 && !err && (
            <div id="tpl-filter-empty" className="col-span-full flex flex-col items-center justify-center gap-2 rounded-lg border border-dashed p-8 text-center text-sm text-muted-foreground">
              <SearchX className="size-5" />
              <p>{t('templates.noMatches')}</p>
              {hasFilter && (
                <Button type="button" variant="outline" size="sm" id="tpl-filter-clear" onClick={clearFilters}>
                  {t('templates.clearFilters')}
                </Button>
              )}
            </div>
          )}
          {filtered?.map(tp => { const tx = text(tp); return (
            <div key={tp.id} data-testid="tpl-card" data-id={tp.id} className="group relative flex flex-col gap-2 rounded-lg border bg-card p-3 text-card-foreground">
              <button type="button" className="flex flex-col gap-2 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring rounded-md" disabled={!!busy}
                onClick={() => use(tp)} aria-label={t('templates.useNamed', { name: tx.name })}>
                <TemplatePreview tpl={tp} />
                <div className="flex items-center gap-2"><span className="font-medium truncate">{tx.name}</span>
                  {busy === tp.id && <Loader2 className="size-4 animate-spin" />}
                  <Badge variant={tp.scope === 'builtin' ? 'secondary' : 'outline'} className="ml-auto shrink-0">{t(`templates.scope.${tp.scope}`)}</Badge></div>
                <p className="text-xs text-muted-foreground line-clamp-2 min-h-8">{tx.description || t('templates.noDescription')}</p>
                {!!tp.requires?.length && (
                  <div className="flex flex-wrap gap-1 pt-0.5">
                    {tp.requires.map(r => (
                      <Badge key={r} variant="outline" size="sm" data-testid={`tpl-req-${r}`}>
                        {t(`templates.requires.${r}`, { defaultValue: r })}
                      </Badge>
                    ))}
                  </div>
                )}
              </button>
              <div className="mt-auto flex items-center gap-1 justify-end">
                {tp.tests > 0 && <span className="mr-auto flex items-center gap-1 text-xs text-muted-foreground" data-testid="tpl-tests"><FlaskConical className="size-3.5" />{t('templates.tests', { count: tp.tests })}</span>}
                <Button variant="ghost" size="sm" data-testid="tpl-export" onClick={() => exp(tp)}><Download />{t('templates.export')}</Button>
                {tp.deletable && <Button variant="ghost" size="sm" data-testid="tpl-delete" className="text-destructive hover:text-destructive" onClick={() => del(tp)}><Trash2 />{t('common.delete')}</Button>}
              </div>
            </div>
          ) })}
        </div>
        {confirmDel.dialog}
        </DialogBody>
      </DialogContent>
    </Dialog>
  )
}
