import { useCallback, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { ArrowLeft, ChevronDown, ChevronRight, Download, Info, PanelLeftClose, PanelLeftOpen, Pencil, Plus, SearchX, Settings, Table2, Trash2, Upload, UserRoundCog } from 'lucide-react'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from '@/components/ui/empty'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { useConfirmDelete } from '@/components/use-confirm-delete'
import { DatasetCsvDialog } from '@/components/datasets/dataset-csv-dialog'
import { DatasetColumnDialog, DatasetFormDialog } from '@/components/datasets/dataset-dialogs'
import { DatasetAccessPanel } from '@/components/datasets/dataset-access-panel'
import { DatasetActionsMenu } from '@/components/datasets/dataset-actions-menu'
import { DatasetFieldIcon } from '@/components/datasets/dataset-field-icon'
import { DatasetGrid } from '@/components/datasets/dataset-grid'
import { useDatasetRelationTargets } from '@/components/datasets/use-dataset-relations'
import { DatasetOwnerDialog } from '@/components/datasets/dataset-owner-dialog'
import { HandbookLink } from '@/components/handbook-link'
import { StudioHeader } from '@/components/studio-header'
import { Tip } from '@/components/tip'
import { api, ApiError } from '@/lib/api'
import { canManageDataset, datasetUrl, displayValue, emptyDatasetFilters, type DatasetFilters, type Dataset, type DatasetColumn, type DatasetPage, type DatasetSummary, type DatasetTeam } from '@/lib/datasets'
import { can, useMe } from '@/lib/rbac'
import { useIsMobile } from '@/lib/use-viewport-width'
import { useLoadWhen } from '@/lib/use-when'
import { cn } from '@/lib/utils'

const SIDEBAR_KEY = 'studio-dataset-sidebar-collapsed'

export function DatasetsPage() {
  const { t } = useTranslation()
  const { id } = useParams()
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const requestedTab = searchParams.get('tab')
  const tab = requestedTab === 'schema' || requestedTab === 'access' ? requestedTab : 'rows'
  function changeTab(value: string) {
    setSearchParams(params => {
      const next = new URLSearchParams(params)
      if (value === 'rows') next.delete('tab')
      else next.set('tab', value)
      if (value !== 'access') next.delete('workflow')
      return next
    })
  }
  const me = useMe()
  const editable = can(me, 'resources.manage')
  const confirm = useConfirmDelete()
  const datasetMenu = useRef<HTMLButtonElement>(null)
  const lostDataset = useRef<string | null>(null)
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem(SIDEBAR_KEY) === '1')
  const mobile = useIsMobile()
  const mobileDetail = mobile && Boolean(id)
  const mobileList = mobile && !id
  const sidebarCollapsed = !mobile && collapsed
  const [viewOnlyOpen, setViewOnlyOpen] = useState(false)
  const [catalog, setCatalog] = useState<DatasetPage<DatasetSummary> | null>(null)
  const [catalogError, setCatalogError] = useState('')
  const [detailFailure, setDetailFailure] = useState<{ id: string; message: string; missing: boolean; accessLost?: boolean } | null>(null)
  const [teams, setTeams] = useState<DatasetTeam[] | null>(null)
  const [dataset, setDataset] = useState<Dataset | null>(null)
  const [datasetDialog, setDatasetDialog] = useState<'create' | 'edit' | null>(null)
  const [ownerId, setOwnerId] = useState<string | null>(null)
  const [csv, setCsv] = useState<{ dataset?: Dataset; initial?: { name: string; teamId: string | null } } | null>(null)
  const [csvNotice, setCsvNotice] = useState<{ id: string; count: number } | null>(null)
  const [csvError, setCsvError] = useState('')
  const [columnDialog, setColumnDialog] = useState<DatasetColumn | 'new' | null>(null)
  const [gridFilter, setGridFilter] = useState<{ id: string; seq: number; filters: DatasetFilters } | null>(null)
  const current = dataset?.id === id ? dataset : null
  const relationTargets = useDatasetRelationTargets(current, !!current && tab === 'schema' && (!!columnDialog || current.columns.some(column => column.kind === 'relation')))
  const manageable = !!current && canManageDataset(me, current)
  const manageNote = editable && !manageable ? t('dataset.manageOnly') : undefined
  const detailError = detailFailure?.id === id ? detailFailure?.message : undefined
  const missing = detailFailure?.id === id && !!detailFailure?.missing
  const viewOnly = me && !editable ? t('dataset.viewOnlyReason') : undefined
  /** Why dataset-level controls (edit, access, delete, schema) are disabled: no permission at all, or not the owner. */
  const datasetNote = viewOnly ?? manageNote

  const loadCatalog = useCallback(async (offset = 0) => {
    try {
      const page = await api<DatasetPage<DatasetSummary>>(`${datasetUrl()}?offset=${offset}`)
      setCatalog(previous => ({
        ...page, items: (offset ? [...previous?.items ?? [], ...page.items] : page.items).filter(item => item.id !== lostDataset.current),
      }))
      setCatalogError('')
    } catch (error) {
      setCatalogError(error instanceof Error ? error.message : t('errors.INTERNAL_ERROR'))
    }
  }, [t])

  useLoadWhen(true, () => { void loadCatalog() })
  useEffect(() => {
    let active = true
    api<{ teams: DatasetTeam[] }>('/api/teams').then(result => { if (active) setTeams(result.teams) })
      .catch(error => { if (active) setCatalogError(error.message) })
    return () => { active = false }
  }, [])

  const [detailRefresh, setDetailRefresh] = useState(0)
  const reloadDataset = useCallback(() => {
    setDetailFailure(null)
    setDetailRefresh(current => current + 1)
  }, [])
  const readDataset = useCallback(async (datasetId: string, signal: AbortSignal) => {
    const data = await api<Dataset>(datasetUrl(datasetId), { signal })
    if (!signal.aborted && lostDataset.current !== datasetId) setDataset(previous =>
      previous?.id === data.id && previous.revision === data.revision ? previous : data)
    return data
  }, [])
  useEffect(() => { lostDataset.current = null }, [id])
  useEffect(() => {
    const controller = new AbortController()
    if (id) void readDataset(id, controller.signal)
      .then(() => { if (!controller.signal.aborted && lostDataset.current !== id) setDetailFailure(null) })
      .catch(error => {
        if (controller.signal.aborted || lostDataset.current === id) return
        setDataset(null)
        setDetailFailure({ id, message: error.message, missing: error instanceof ApiError && error.code === 'DATASET_NOT_FOUND' })
      })
    return () => controller.abort()
  }, [detailRefresh, id, readDataset])

  const onAccessLost = useCallback(() => {
    if (!id) return
    lostDataset.current = id
    setDataset(null)
    setDetailFailure({ id, message: t('dataset.liveAccessLost'), missing: true, accessLost: true })
    setCatalog(previous => previous && { ...previous, items: previous.items.filter(item => item.id !== id) })
    setDatasetDialog(null)
    setColumnDialog(null)
    setOwnerId(null)
    setCsv(null)
    setCsvNotice(null)
    setCsvError('')
    setGridFilter(null)
  }, [id, t])

  function saveDataset(data: Dataset) {
    if (lostDataset.current === data.id) return
    setDatasetDialog(null)
    setDataset(data)
    void loadCatalog()
    if (id !== data.id) navigate(`/datasets/${data.id}`)
  }

  async function exportCsv(data: Dataset) {
    setCsvError('')
    try {
      const blob = await api<Blob>(`${datasetUrl(data.id)}/csv`, { response: 'blob' })
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = `${data.name}.csv`
      link.click()
      window.setTimeout(() => URL.revokeObjectURL(url), 0)
    } catch (failure) {
      setCsvError(failure instanceof Error ? failure.message : t('errors.INTERNAL_ERROR'))
    }
  }

  function askDeleteDataset(data: Dataset) {
    confirm.ask({ name: data.name, title: t('dataset.deleteDataset'), description: t('dataset.deleteDatasetBody'),
      onConfirm: async () => {
        await api(`${datasetUrl(data.id)}?revision=${data.revision}`, { method: 'DELETE' })
        setDataset(null)
        navigate('/datasets')
        void loadCatalog()
      },
    })
  }

  function askDeleteColumn(data: Dataset, column: DatasetColumn) {
    confirm.ask({ name: column.label, title: t('dataset.deleteColumn'), description: t('dataset.deleteColumnBody'),
      onConfirm: async () => {
        setDataset(await api<Dataset>(`${datasetUrl(data.id)}/columns/${encodeURIComponent(column.key)}?revision=${data.revision}`, { method: 'DELETE' }))
      },
    })
  }

  const scopeName = (item: DatasetSummary) => item.team_id
    ? teams?.find(team => team.id === item.team_id)?.name ?? t('dataset.team')
    : t('dataset.personal')

  const groups = new Map<string, DatasetSummary[]>()
  for (const item of catalog?.items ?? []) {
    const key = item.team_id ?? 'personal'
    const group = groups.get(key)
    if (group) group.push(item)
    else groups.set(key, [item])
  }

  const mobileEmpty = mobileList && Boolean(catalog && !catalog.items.length)
  const viewOnlyNotice = viewOnly ? <div className={cn('flex gap-2 px-4 pt-2 text-xs text-muted-foreground md:items-start md:px-6 md:pt-4 md:text-sm',
    mobileDetail && 'bg-muted/30 px-3 py-2', viewOnlyOpen ? 'items-start' : 'items-center')}>
    <Info className={cn('size-4 shrink-0 md:mt-0.5', viewOnlyOpen && 'mt-0.5')} aria-hidden="true" />
    <p id="dataset-view-only" className={cn('min-w-0 flex-1', !viewOnlyOpen && 'max-md:line-clamp-1')}>{viewOnly}</p>
    <Button type="button" variant="ghost" size="icon-xs" className={cn('shrink-0 md:hidden', viewOnlyOpen && '-mt-1')}
      aria-expanded={viewOnlyOpen} aria-controls="dataset-view-only"
      aria-label={t(viewOnlyOpen ? 'dataset.hideNotice' : 'dataset.showNotice')}
      onClick={() => setViewOnlyOpen(open => !open)}>
      <ChevronDown className={cn('transition-transform', viewOnlyOpen && 'rotate-180')} />
    </Button>
  </div> : null
  const datasetActionsMenu = current ? <DatasetActionsMenu size="icon" icon={Settings} label={t('dataset.datasetActions')} triggerRef={datasetMenu}
    edit={{ label: t('dataset.editDataset'), onSelect: () => setDatasetDialog('edit'), disabled: !manageable }}
    actions={[
      { icon: Upload, label: t('dataset.importCsv'), onSelect: () => setCsv({ dataset: current }), disabled: !editable },
      { icon: Download, label: t('dataset.exportCsv'), onSelect: () => { void exportCsv(current) } },
      ...(current.team_id && can(me, 'org.manage') ? [{ icon: UserRoundCog, label: t('dataset.transferOwner'), onSelect: () => setOwnerId(current.id) }] : []),
    ]}
    note={datasetNote}
    remove={{ label: t('dataset.deleteDataset'), onSelect: () => askDeleteDataset(current), disabled: !manageable }} /> : null

  return <div className="flex min-h-dvh flex-col bg-background text-foreground">
    {!mobileDetail && <StudioHeader active="datasets" />}
    <main className={cn('grid w-full flex-1 max-md:content-start', sidebarCollapsed
      ? 'md:grid-cols-[3.25rem_minmax(0,1fr)]' : 'md:grid-cols-[13rem_minmax(0,1fr)]')}>
      {!(mobileDetail || mobileEmpty) && <aside aria-label={t('dataset.catalog')}
        className={cn('min-w-0 border-b bg-sidebar text-sidebar-foreground md:border-r md:border-b-0',
          mobileList && 'space-y-4 max-md:border-b-0 max-md:bg-background max-md:p-4 max-md:text-foreground')}>
        <div className={cn('flex items-center gap-1', mobileList ? 'gap-3' : 'p-2', sidebarCollapsed && 'md:flex-col')}>
          {!mobile && <Tip tip={t(sidebarCollapsed ? 'dataset.expandCatalog' : 'dataset.collapseCatalog')}>
            <Button type="button" variant="ghost" size="icon" aria-label={t(sidebarCollapsed ? 'dataset.expandCatalog' : 'dataset.collapseCatalog')}
              aria-controls="dataset-catalog-list" aria-expanded={!sidebarCollapsed} onClick={() => {
                setCollapsed(!collapsed)
                localStorage.setItem(SIDEBAR_KEY, collapsed ? '0' : '1')
              }}>{sidebarCollapsed ? <PanelLeftOpen /> : <PanelLeftClose />}</Button>
          </Tip>}
          <h1 className={cn('min-w-0 flex-1 truncate font-semibold', mobileList ? 'text-2xl tracking-tight' : 'text-sm', sidebarCollapsed && 'md:sr-only')}>{t('dataset.title')}</h1>
          <Tip tip={viewOnly ?? t('dataset.createDataset')}>
            <span className={cn('inline-flex', sidebarCollapsed && 'ml-auto md:ml-0')} tabIndex={viewOnly ? 0 : undefined}>
              <Button size="icon" variant="outline" disabled={!editable} aria-describedby={viewOnly ? 'dataset-view-only' : undefined}
                aria-label={t('dataset.createDataset')} onClick={() => setDatasetDialog('create')}><Plus /></Button>
            </span>
          </Tip>
        </div>
        {mobileList && !mobileEmpty && viewOnly && <Alert>
          <Info aria-hidden="true" />
          <AlertDescription id="dataset-view-only">{viewOnly}</AlertDescription>
        </Alert>}
        <div id="dataset-catalog-list" className={cn(mobileList ? 'space-y-4' : 'space-y-2 px-2 pb-2', sidebarCollapsed && 'max-md:hidden')}>
          {catalogError && !sidebarCollapsed && <Alert variant="destructive"><AlertDescription>{catalogError}
            <Button variant="outline" onClick={() => void loadCatalog()}>{t('common.retry')}</Button>
          </AlertDescription></Alert>}
          {!catalog && !catalogError && !sidebarCollapsed && <p className="text-sm text-muted-foreground">{t('common.loading')}</p>}
          {catalog && !catalog.items.length && !sidebarCollapsed && <p className="text-sm text-muted-foreground">{t('dataset.noDatasets')}</p>}
          {Array.from(groups, ([scope, items]) => mobileList ? (
            <div key={scope} className="space-y-2">
              <h2 className="truncate text-xs font-medium text-muted-foreground">{scopeName(items[0])}</h2>
              <div className="divide-y overflow-hidden rounded-lg border bg-card">
                {items.map(item => (
                  <Link
                    key={item.id}
                    to={`/datasets/${item.id}`}
                    aria-label={item.name}
                    aria-current={item.id === id ? 'page' : undefined}
                    className="flex min-h-11 items-center gap-3 px-3.5 py-2.5 text-sm font-medium text-card-foreground transition-colors hover:bg-accent/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring"
                  >
                    <Table2 aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" />
                    <span className="min-w-0 flex-1 truncate">{item.name}</span>
                    <ChevronRight aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" />
                  </Link>
                ))}
              </div>
            </div>
          ) : (
            <div key={scope} className="grid gap-1">
              {!sidebarCollapsed && <span className="truncate px-2 text-xs font-medium text-muted-foreground">{scopeName(items[0])}</span>}
              {items.map(item => {
                const entry = <Button key={item.id} asChild size={sidebarCollapsed ? 'icon' : 'default'} variant={item.id === id ? 'secondary' : 'ghost'}
                  className={cn('min-w-0', !sidebarCollapsed && 'justify-start')}>
                  <Link to={`/datasets/${item.id}`} aria-label={item.name} aria-current={item.id === id ? 'page' : undefined}>
                    <Table2 />{!sidebarCollapsed && <span className="truncate">{item.name}</span>}
                    {mobile && <ChevronRight aria-hidden="true" className="ml-auto text-muted-foreground" />}
                  </Link>
                </Button>
                return sidebarCollapsed ? <Tooltip key={item.id}>
                  <TooltipTrigger asChild>{entry}</TooltipTrigger>
                  <TooltipContent side="right" sideOffset={8}>{item.name}</TooltipContent>
                </Tooltip> : entry
              })}
            </div>
          ))}
          {catalog?.next_offset != null && <Tip tip={t('dataset.moreDatasets')}>
            <Button variant="outline" size={sidebarCollapsed ? 'icon' : 'default'} className={cn(mobileList && 'w-full')}
              aria-label={t('dataset.moreDatasets')} onClick={() => void loadCatalog(catalog.next_offset!)}>
              {sidebarCollapsed ? <Plus /> : t('dataset.moreDatasets')}
            </Button>
          </Tip>}
        </div>
      </aside>}
      {!(mobileList && !mobileEmpty) && <section className={cn('min-w-0', mobileDetail ? 'flex flex-col' : 'space-y-2 md:space-y-3')}>
        {mobileDetail && <header data-testid="dataset-mobile-header" className="flex h-14 shrink-0 items-center gap-2 border-b bg-background px-2">
          <Tip tip={t('dataset.backToDatasets')}>
            <Button variant="ghost" size="icon" asChild>
              <Link to="/datasets" id="dataset-back-btn" aria-label={t('dataset.backToDatasets')}><ArrowLeft /></Link>
            </Button>
          </Tip>
          <div className="min-w-0 flex-1">
            <h1 className="truncate text-sm font-semibold">{current ? current.name : t('dataset.title')}</h1>
            {current?.description && <p title={current.description} className="truncate text-xs text-muted-foreground">{current.description}</p>}
          </div>
          {datasetActionsMenu}
        </header>}
        {viewOnlyNotice}
        {missing && <Empty className="m-4 w-auto border" data-testid="dataset-not-found">
          <EmptyHeader>
            <EmptyMedia variant="icon"><SearchX /></EmptyMedia>
            <EmptyTitle>{t('dataset.notFoundTitle')}</EmptyTitle>
            <EmptyDescription role={detailFailure?.accessLost ? 'alert' : undefined}>
              {detailFailure?.accessLost ? detailError : t('dataset.notFoundDescription')}
            </EmptyDescription>
          </EmptyHeader>
          <EmptyContent><Button asChild variant="outline"><Link to="/datasets">{t('dataset.backToDatasets')}</Link></Button></EmptyContent>
        </Empty>}
        {detailError && !missing && <Alert variant="destructive" className="m-4 w-auto"><AlertDescription>{detailError}
          <Button variant="outline" onClick={reloadDataset}>{t('common.retry')}</Button>
        </AlertDescription></Alert>}
        {!id && catalog && !catalog.items.length && <Empty className="m-4 w-auto border" data-testid="dataset-empty">
          <EmptyHeader>
            <EmptyMedia variant="icon"><Table2 /></EmptyMedia>
            <EmptyTitle>{t('dataset.emptyTitle')}</EmptyTitle>
            <EmptyDescription>{t('dataset.emptyDescription')}</EmptyDescription>
          </EmptyHeader>
          <EmptyContent>
            <div className="flex flex-wrap justify-center gap-2">
              <Button disabled={!editable} aria-describedby={viewOnly ? 'dataset-view-only' : undefined}
                onClick={() => setDatasetDialog('create')}><Plus />{t('dataset.createDataset')}</Button>
              <Button variant="outline" disabled={!editable} aria-describedby={viewOnly ? 'dataset-view-only' : undefined}
                onClick={() => setCsv({ initial: { name: '', teamId: null } })}><Upload />{t('dataset.importCsv')}</Button>
            </div>
            <span className="text-sm text-muted-foreground"><HandbookLink page="guide/datasets" label={t('dataset.learnMore')} /></span>
          </EmptyContent>
        </Empty>}
        {!current && !detailError && !(!id && catalog && !catalog.items.length) && <Card className="m-4 gap-2 p-4">
          <h2 className="font-medium">{id || !catalog ? t('common.loading') : t('dataset.selectDataset')}</h2>
          {!id && catalog && <p className="text-sm text-muted-foreground">{t('dataset.selectDatasetDescription')}</p>}
        </Card>}
        {current && <>
          {!mobileDetail && <div className="flex items-start justify-between gap-2 px-4 pt-2 md:px-6 md:pt-4">
            <div className="min-w-0 space-y-0.5 md:space-y-1">
              <div className="hidden items-center gap-1 text-xs text-muted-foreground md:flex"><Link to="/datasets">{t('dataset.title')}</Link><ChevronRight aria-hidden="true" className="size-3" /><span aria-current="page">{current.name}</span></div>
              <h2 className="break-words text-lg font-semibold tracking-tight md:text-2xl">{current.name}</h2>
              {current.description && <p title={current.description} className="break-words text-xs text-muted-foreground max-md:line-clamp-1 md:text-sm">{current.description}</p>}
            </div>
            {datasetActionsMenu}
          </div>}
          {csvError && <Alert variant="destructive" className="mx-3 mt-2 md:mx-4"><AlertDescription>{csvError}</AlertDescription></Alert>}
          {csvNotice?.id === current.id && <p role="status" className="px-3 pt-2 text-sm text-muted-foreground md:px-4">{t('dataset.csvImported', { count: csvNotice.count })}</p>}
          <Tabs value={tab} onValueChange={changeTab} className="gap-0">
            <TabsList variant="panel" className={cn((!mobileDetail || Boolean(viewOnly)) && 'border-t')} aria-label={t('dataset.title')}>
              <TabsTrigger value="rows" className="flex-none">{t('dataset.rows')}</TabsTrigger>
              <TabsTrigger value="schema" className="flex-none">{t('dataset.schema')}</TabsTrigger>
              <TabsTrigger value="access" className="flex-none">{t('dataset.access')}</TabsTrigger>
            </TabsList>
            <TabsContent value="rows">
              <DatasetGrid viewOnlyId={viewOnly ? 'dataset-view-only' : undefined}
                key={`${current.id}-${gridFilter?.id === current.id ? gridFilter.seq : 0}`} dataset={current} editable={editable}
                reloadDataset={reloadDataset} readDataset={readDataset} onAccessLost={onAccessLost} initialFilters={gridFilter?.id === current.id ? gridFilter.filters : undefined} />
            </TabsContent>
            <TabsContent value="schema" className="space-y-3 p-4 md:px-6">
              <div className="flex items-center justify-between gap-2">
                <div className="min-w-0 space-y-1">
                  <p className="text-xs text-muted-foreground">{t('dataset.columnCount', { count: current.columns.length, max: 100 })}</p>
                  {datasetNote && <p id={`${current.id}-schema-note`} className="text-xs text-muted-foreground">{datasetNote}</p>}
                </div>
                <Button disabled={!manageable} aria-describedby={datasetNote ? `${current.id}-schema-note` : undefined}
                  onClick={() => setColumnDialog('new')}><Plus />{t('dataset.addColumn')}</Button>
              </div>
                <div className="rounded-md border">
                  <Table aria-label={t('dataset.schema')}>
                    <TableHeader><TableRow>
                      <TableHead scope="col">{t('dataset.columnLabel')}</TableHead>
                      <TableHead scope="col">{t('dataset.fieldKey')}</TableHead>
                      <TableHead scope="col">{t('dataset.columnType')}</TableHead>
                      <TableHead scope="col">{t('dataset.constraints')}</TableHead>
                      <TableHead scope="col">{t('dataset.defaultValue')}</TableHead>
                      <TableHead scope="col"><span className="sr-only">{t('dataset.actions')}</span></TableHead>
                    </TableRow></TableHeader>
                    <TableBody>
                      {!current.columns.length && <TableRow><TableCell colSpan={6}>{t('dataset.noColumns')}</TableCell></TableRow>}
                      {current.columns.map(column => {
                        const target = relationTargets.items.find(item => item.id === column.relation?.target_dataset_id)
                        return <TableRow key={column.key}>
                          <TableCell><div className="flex items-center gap-1.5"><DatasetFieldIcon kind={column.formula ? 'formula' : column.kind} />{column.label}</div></TableCell>
                          <TableCell className="font-mono">{column.key}</TableCell>
                          <TableCell>
                            {t(column.formula ? 'dataset.formula.type' : 'dataset.kind.' + column.kind)}
                            {column.relation && <div className="text-xs text-muted-foreground">
                              {target ? <Link className="underline" to={`/datasets/${target.id}`}>{target.name}</Link>
                                : t(relationTargets.loading ? 'common.loading' : 'dataset.relation.unavailable')}
                            </div>}
                          </TableCell>
                          <TableCell><div className="flex flex-wrap gap-1">
                            {column.required && <Badge variant="outline">{t('dataset.required')}</Badge>}
                            {column.unique && <Badge variant="outline">{t('dataset.unique')}</Badge>}
                          </div></TableCell>
                          <TableCell>{displayValue(column.default, t('dataset.valueTrue'), t('dataset.valueFalse'), column.kind)}</TableCell>
                          <TableCell><div className="flex gap-1">
                            <Button variant="ghost" size="icon-sm" disabled={!manageable} aria-describedby={datasetNote ? `${current.id}-schema-note` : undefined}
                              aria-label={t('dataset.editColumnNamed', { name: column.label })} onClick={() => setColumnDialog(column)}><Pencil /></Button>
                            <Button variant="ghost" size="icon-sm" className="text-destructive" disabled={!manageable}
                              aria-describedby={datasetNote ? `${current.id}-schema-note` : undefined}
                              aria-label={t('dataset.deleteColumn')} onClick={() => askDeleteColumn(current, column)}><Trash2 /></Button>
                          </div></TableCell>
                        </TableRow>
                      })}
                    </TableBody>
                  </Table>
                </div>
            </TabsContent>
            <TabsContent value="access">
              {manageable ? <DatasetAccessPanel key={current.id} dataset={current} workflow={searchParams.get('workflow') ?? undefined} />
                : <p className="p-4 text-sm text-muted-foreground">{datasetNote}</p>}
            </TabsContent>
          </Tabs>
        </>}
      </section>}
    </main>
    {datasetDialog && (datasetDialog === 'create' || current) && <DatasetFormDialog dataset={datasetDialog === 'edit' ? current ?? undefined : undefined}
      teams={teams} onClose={() => setDatasetDialog(null)} onSave={saveDataset}
      onImportCsv={initial => { setDatasetDialog(null); setCsv({ initial }) }} />}
    {csv && <DatasetCsvDialog dataset={csv.dataset} initial={csv.initial} teams={teams} onClose={() => setCsv(null)}
      onImported={(data, count) => {
        if (lostDataset.current === data.id) return
        setCsv(null)
        setCsvNotice({ id: data.id, count })
        saveDataset(data)
      }} />}
    {current && columnDialog && <DatasetColumnDialog dataset={current} relationTargets={relationTargets} column={columnDialog === 'new' ? undefined : columnDialog}
      onClose={() => setColumnDialog(null)} onSave={data => { setDataset(data); setColumnDialog(null) }}
      onShowDuplicates={({ field, value }) => {
        setColumnDialog(null)
        changeTab('rows')
        setGridFilter(previous => ({ id: current.id, seq: (previous?.seq ?? 0) + 1, filters: { ...emptyDatasetFilters(), children: [{ type: 'rule', field, op: 'eq', value }] } }))
      }} />}
    {current && ownerId === current.id && <DatasetOwnerDialog dataset={current} onClose={() => setOwnerId(null)}
      onSave={data => { saveDataset(data); setOwnerId(null) }} />}
    {confirm.dialog}
  </div>
}
