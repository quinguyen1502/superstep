import { useCallback, useEffect, useState } from 'react'
import { ChevronRight, FolderOpen, PanelLeftClose, PanelLeftOpen, Plus, TriangleAlert } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { StorageCollectionPanel } from '@/components/storage/storage-collection-panel'
import { StorageCreateDialog } from '@/components/storage/storage-create-dialog'
import { StudioHeader } from '@/components/studio-header'
import { Tip } from '@/components/tip'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from '@/components/ui/empty'
import { Skeleton } from '@/components/ui/skeleton'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { api, ApiError } from '@/lib/api'
import { type Team, type Teams } from '@/lib/rbac'
import { collectionsUrl, storagePath, type StorageCatalog } from '@/lib/storage'
import { useIsMobile } from '@/lib/use-viewport-width'
import { cn } from '@/lib/utils'

const SIDEBAR_KEY = 'studio-storage-sidebar-collapsed'

export function StorageLibraryPage() {
  const { t } = useTranslation()
  const { id } = useParams()
  const [searchParams, setSearchParams] = useSearchParams()
  const navigate = useNavigate()
  const rawTab = searchParams.get('tab')
  const requestedTab = rawTab === 'access' ? 'access' : rawTab === 'shares' ? 'shares' : 'files'
  const grantWorkflow = searchParams.get('workflow') ?? undefined
  const mobile = useIsMobile()
  const mobileDetail = mobile && Boolean(id)
  const mobileList = mobile && !id
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem(SIDEBAR_KEY) === '1')
  const sidebarCollapsed = !mobile && collapsed
  const [catalog, setCatalog] = useState<StorageCatalog | null>(null)
  const [catalogError, setCatalogError] = useState<Error | null>(null)
  const [teams, setTeams] = useState<Team[] | null>(null)
  const [teamsError, setTeamsError] = useState('')
  const [offset, setOffset] = useState(0)
  const [revision, setRevision] = useState(0)
  const [creating, setCreating] = useState(false)
  const disabled = catalogError instanceof ApiError && catalogError.code === 'STORAGE_DISABLED'
  const mobileEmpty = mobileList && Boolean(catalog && !catalog.items.length)

  const refreshCatalog = useCallback(() => {
    setCatalog(null)
    setCatalogError(null)
    setTeams(null)
    setTeamsError('')
    setOffset(0)
    setRevision(value => value + 1)
  }, [])

  useEffect(() => {
    const controller = new AbortController()
    void api<StorageCatalog>(`${collectionsUrl}?offset=${offset}`, { signal: controller.signal }).then(page => {
      if (controller.signal.aborted) return
      setCatalog(previous => ({
        ...page, items: offset && previous
          ? [...previous.items, ...page.items.filter(item => !previous.items.some(collection => collection.id === item.id))]
          : page.items,
      }))
    }).catch((error: Error) => {
      if (controller.signal.aborted) return
      setCatalog(null)
      setCatalogError(error)
      setTeams(null)
      setTeamsError('')
    })
    return () => controller.abort()
  }, [offset, revision])

  const canListTeams = !!catalog
  useEffect(() => {
    if (!canListTeams) return
    const controller = new AbortController()
    void api<Teams>('/api/teams', { signal: controller.signal }).then(data => {
      if (!controller.signal.aborted) setTeams(data.teams)
    }).catch((error: Error) => {
      if (!controller.signal.aborted) setTeamsError(error.message)
    })
    return () => controller.abort()
  }, [canListTeams, revision])

  const groups = new Map<string | null, StorageCatalog['items']>()
  for (const collection of catalog?.items ?? []) {
    const group = groups.get(collection.team_id)
    if (group) group.push(collection)
    else groups.set(collection.team_id, [collection])
  }
  const createButton = <Button onClick={() => setCreating(true)}><Plus />{t('storage.createCollection')}</Button>

  return <div className="flex min-h-dvh flex-col bg-background text-foreground">
    {!mobileDetail && <StudioHeader active="storage" />}
    <main className={cn('grid w-full flex-1 max-md:content-start', sidebarCollapsed
      ? 'md:grid-cols-[3.25rem_minmax(0,1fr)]' : 'md:grid-cols-[13rem_minmax(0,1fr)]')}>
      {!(mobileDetail || mobileEmpty || Boolean(mobileList && catalogError)) && <aside aria-label={t('storage.collections')}
        className={cn('min-w-0 border-b bg-sidebar text-sidebar-foreground md:border-r md:border-b-0',
          mobileList && 'space-y-4 max-md:border-b-0 max-md:bg-background max-md:p-4 max-md:text-foreground')}>
        <div className={cn('flex items-center gap-1', mobileList ? 'gap-3' : 'p-2', sidebarCollapsed && 'md:flex-col')}>
          {!mobile && <Tip tip={t(sidebarCollapsed ? 'storage.expandCatalog' : 'storage.collapseCatalog')}>
            <Button type="button" variant="ghost" size="icon"
              aria-label={t(sidebarCollapsed ? 'storage.expandCatalog' : 'storage.collapseCatalog')}
              aria-controls="storage-catalog-list" aria-expanded={!sidebarCollapsed}
              onClick={() => {
                setCollapsed(!collapsed)
                localStorage.setItem(SIDEBAR_KEY, collapsed ? '0' : '1')
              }}>
              {sidebarCollapsed ? <PanelLeftOpen /> : <PanelLeftClose />}
            </Button>
          </Tip>}
          <h1 className={cn('min-w-0 flex-1 truncate font-semibold', mobileList ? 'text-2xl tracking-tight' : 'text-sm', sidebarCollapsed && 'md:sr-only')}>
            {mobileList ? t('storage.title') : <Link to="/storage">{t('storage.title')}</Link>}
          </h1>
          {catalog?.can_create && !!catalog.items.length && <Tip tip={t('storage.createCollection')}>
            <span className={cn('inline-flex', sidebarCollapsed && 'ml-auto md:ml-0')}>
              <Button variant="outline" size="icon" aria-label={t('storage.createCollection')}
                onClick={() => setCreating(true)}><Plus /></Button>
            </span>
          </Tip>}
        </div>
        <nav id="storage-catalog-list" aria-label={t('storage.collections')}
          className={cn(mobileList ? 'space-y-4' : 'max-h-56 space-y-2 overflow-auto px-2 pb-2 md:max-h-none', sidebarCollapsed && 'max-md:hidden')}>
          {!catalog && !catalogError && !sidebarCollapsed && <div role="status" className="space-y-2">
            <span className="sr-only">{t('common.loading')}</span><Skeleton className="h-8 w-full" />
          </div>}
          {Array.from(groups, ([teamId, collections]) => {
            const scopeLabel = teamId ? teams?.find(team => team.id === teamId)?.name ?? t('dataset.team') : t('dataset.personal')
            return mobileList ? (
              <div key={teamId ?? 'personal'} className="space-y-2">
                <h2 className="truncate text-xs font-medium text-muted-foreground">{scopeLabel}</h2>
                <div className="divide-y overflow-hidden rounded-lg border bg-card">
                  {collections.map(collection => (
                    <Link
                      key={collection.id}
                      to={storagePath(collection.id)}
                      aria-label={collection.name}
                      aria-current={collection.id === id ? 'page' : undefined}
                      className="flex min-h-11 items-center gap-3 px-3.5 py-2.5 text-sm font-medium text-card-foreground transition-colors hover:bg-accent/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring"
                    >
                      <FolderOpen aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" />
                      <span className="min-w-0 flex-1 truncate">{collection.name}</span>
                      <ChevronRight aria-hidden="true" className="size-4 shrink-0 text-muted-foreground" />
                    </Link>
                  ))}
                </div>
              </div>
            ) : (
              <div key={teamId ?? 'personal'} className="grid gap-1">
                {!sidebarCollapsed && <p className="truncate px-2 text-xs font-medium text-muted-foreground">{scopeLabel}</p>}
                {collections.map(collection => {
                  const entry = <Button key={collection.id} asChild size={sidebarCollapsed ? 'icon' : 'default'}
                    variant={collection.id === id ? 'secondary' : 'ghost'}
                    className={cn('min-w-0', !sidebarCollapsed && 'justify-start')}>
                    <Link to={storagePath(collection.id)} aria-label={collection.name} aria-current={collection.id === id ? 'page' : undefined}>
                      <FolderOpen aria-hidden="true" />{!sidebarCollapsed && <span className="truncate">{collection.name}</span>}
                    </Link>
                  </Button>
                  return sidebarCollapsed ? <Tooltip key={collection.id}>
                    <TooltipTrigger asChild>{entry}</TooltipTrigger>
                    <TooltipContent side="right" sideOffset={8}>{collection.name}</TooltipContent>
                  </Tooltip> : entry
                })}
              </div>
            )
          })}
          {catalog?.next_offset != null && <Tip tip={t('storage.moreCollections')}>
            <Button variant="outline" size={sidebarCollapsed ? 'icon' : 'default'} className={cn(mobileList && 'w-full')}
              aria-label={t('storage.moreCollections')} disabled={offset === catalog.next_offset}
              onClick={() => setOffset(catalog.next_offset!)}>
              {sidebarCollapsed ? <Plus /> : t('storage.moreCollections')}
            </Button>
          </Tip>}
        </nav>
      </aside>}
      {!(mobileList && !mobileEmpty && !catalogError) && <div className="min-w-0">
        {catalogError && <Alert variant={disabled ? 'warning' : 'destructive'} className="m-4 w-auto md:m-6">
          <TriangleAlert />
          <AlertDescription>
            <span>{catalogError.message}</span>
            {!disabled && <Button variant="outline" onClick={refreshCatalog}>{t('common.retry')}</Button>}
          </AlertDescription>
        </Alert>}
        {id && !catalogError && <StorageCollectionPanel key={id} id={id} teams={teams}
          mobileDetail={mobileDetail}
          tab={requestedTab} grantWorkflow={grantWorkflow}
          onTabChange={next => {
            const params = new URLSearchParams(searchParams)
            if (next === 'access' || next === 'shares') params.set('tab', next)
            else { params.delete('tab'); params.delete('workflow') }
            if (next !== 'access') params.delete('workflow')
            setSearchParams(params, { replace: true })
          }}
          onCatalogChange={refreshCatalog} />}
        {!id && catalog && <Empty className="m-4 w-auto border border-dashed md:m-6">
          <EmptyHeader>
            <EmptyMedia variant="icon"><FolderOpen /></EmptyMedia>
            <EmptyTitle>{t(catalog.items.length ? 'storage.chooseCollection' : 'storage.noCollections')}</EmptyTitle>
            <EmptyDescription>{t(catalog.items.length ? 'storage.chooseDescription'
              : catalog.can_create ? 'storage.noCollectionsDescription' : 'storage.noCollectionsReadOnly')}</EmptyDescription>
          </EmptyHeader>
          {catalog.can_create && !catalog.items.length && <EmptyContent>{createButton}</EmptyContent>}
        </Empty>}
      </div>}
    </main>
    {creating && <StorageCreateDialog teams={teams} teamsError={teamsError} onAccessChanged={refreshCatalog}
      onClose={() => setCreating(false)} onCreated={collection => {
        setCreating(false)
        refreshCatalog()
        navigate(storagePath(collection.id))
      }} />}
  </div>
}
