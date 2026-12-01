import { useCallback, useEffect, useState } from 'react'
import { FolderOpen, PanelLeftClose, PanelLeftOpen, Plus, TriangleAlert } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { LanguageSwitcher } from '@/components/language-switcher'
import { Logo } from '@/components/logo'
import { StorageCollectionPanel } from '@/components/storage/storage-collection-panel'
import { StorageCreateDialog } from '@/components/storage/storage-create-dialog'
import { StudioResourceNav } from '@/components/studio-resource-nav'
import { ThemeToggle } from '@/components/theme-toggle'
import { Tip } from '@/components/tip'
import { UserMenu } from '@/components/user-menu'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from '@/components/ui/empty'
import { Skeleton } from '@/components/ui/skeleton'
import { Tooltip, TooltipContent, TooltipTrigger } from '@/components/ui/tooltip'
import { api, ApiError } from '@/lib/api'
import { type Team, type Teams } from '@/lib/rbac'
import { collectionsUrl, storagePath, type StorageCatalog } from '@/lib/storage'
import { cn } from '@/lib/utils'

const SIDEBAR_KEY = 'studio-storage-sidebar-collapsed'

export function StorageLibraryPage() {
  const { t } = useTranslation()
  const { id } = useParams()
  const [searchParams, setSearchParams] = useSearchParams()
  const navigate = useNavigate()
  const requestedTab = searchParams.get('tab') === 'access' ? 'access' : 'files'
  const grantWorkflow = searchParams.get('workflow') ?? undefined
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem(SIDEBAR_KEY) === '1')
  const [catalog, setCatalog] = useState<StorageCatalog | null>(null)
  const [catalogError, setCatalogError] = useState<Error | null>(null)
  const [teams, setTeams] = useState<Team[] | null>(null)
  const [teamsError, setTeamsError] = useState('')
  const [offset, setOffset] = useState(0)
  const [revision, setRevision] = useState(0)
  const [creating, setCreating] = useState(false)
  const disabled = catalogError instanceof ApiError && catalogError.code === 'STORAGE_DISABLED'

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
    <header className="flex min-h-14 flex-wrap items-center gap-3 border-b px-4 max-md:py-2 md:px-6">
      <Link to="/workflows"><Logo /></Link>
      <StudioResourceNav active="storage" />
      <div className="ml-auto flex items-center gap-1"><LanguageSwitcher /><ThemeToggle /><UserMenu /></div>
    </header>
    <main className={cn('grid w-full flex-1 max-md:content-start', collapsed
      ? 'md:grid-cols-[3.25rem_minmax(0,1fr)]' : 'md:grid-cols-[13rem_minmax(0,1fr)]')}>
      <aside aria-label={t('storage.collections')} className="min-w-0 border-b bg-sidebar text-sidebar-foreground md:border-r md:border-b-0">
        <div className={cn('flex items-center gap-1 p-2', collapsed && 'md:flex-col')}>
          <Tip tip={t(collapsed ? 'storage.expandCatalog' : 'storage.collapseCatalog')}>
            <Button type="button" variant="ghost" size="icon"
              aria-label={t(collapsed ? 'storage.expandCatalog' : 'storage.collapseCatalog')}
              aria-controls="storage-catalog-list" aria-expanded={!collapsed}
              onClick={() => {
                setCollapsed(!collapsed)
                localStorage.setItem(SIDEBAR_KEY, collapsed ? '0' : '1')
              }}>
              {collapsed ? <PanelLeftOpen /> : <PanelLeftClose />}
            </Button>
          </Tip>
          <h1 className={cn('min-w-0 flex-1 truncate text-sm font-semibold', collapsed && 'sr-only')}>
            <Link to="/storage">{t('storage.title')}</Link>
          </h1>
          {catalog?.can_create && !!catalog.items.length && <Tip tip={t('storage.createCollection')}>
            <span className={cn('inline-flex', collapsed && 'ml-auto md:ml-0')}>
              <Button variant="outline" size="icon" aria-label={t('storage.createCollection')}
                onClick={() => setCreating(true)}><Plus /></Button>
            </span>
          </Tip>}
        </div>
        <nav id="storage-catalog-list" aria-label={t('storage.collections')}
          className={cn('max-h-56 space-y-2 overflow-auto px-2 pb-2 md:max-h-none', collapsed && 'max-md:hidden')}>
          {!catalog && !catalogError && !collapsed && <div role="status" className="space-y-2">
            <span className="sr-only">{t('common.loading')}</span><Skeleton className="h-8 w-full" />
          </div>}
          {Array.from(groups, ([teamId, collections]) => <div key={teamId ?? 'personal'} className="grid gap-1">
            {!collapsed && <p className="truncate px-2 text-xs font-medium text-muted-foreground">
              {teamId ? teams?.find(team => team.id === teamId)?.name ?? t('dataset.team') : t('dataset.personal')}
            </p>}
            {collections.map(collection => {
              const entry = <Button key={collection.id} asChild size={collapsed ? 'icon' : 'default'}
                variant={collection.id === id ? 'secondary' : 'ghost'}
                className={cn('min-w-0', !collapsed && 'justify-start')}>
                <Link to={storagePath(collection.id)} aria-label={collection.name} aria-current={collection.id === id ? 'page' : undefined}>
                  <FolderOpen aria-hidden="true" />{!collapsed && <span className="truncate">{collection.name}</span>}
                </Link>
              </Button>
              return collapsed ? <Tooltip key={collection.id}>
                <TooltipTrigger asChild>{entry}</TooltipTrigger>
                <TooltipContent side="right" sideOffset={8}>{collection.name}</TooltipContent>
              </Tooltip> : entry
            })}
          </div>)}
          {catalog?.next_offset != null && <Tip tip={t('storage.moreCollections')}>
            <Button variant="outline" size={collapsed ? 'icon' : 'default'} aria-label={t('storage.moreCollections')}
              disabled={offset === catalog.next_offset}
              onClick={() => setOffset(catalog.next_offset!)}>
              {collapsed ? <Plus /> : t('storage.moreCollections')}
            </Button>
          </Tip>}
        </nav>
      </aside>
      <div className="min-w-0">
        {catalogError && <Alert variant={disabled ? 'warning' : 'destructive'} className="m-4 w-auto md:m-6">
          <TriangleAlert />
          <AlertDescription>
            <span>{catalogError.message}</span>
            {!disabled && <Button variant="outline" onClick={refreshCatalog}>{t('common.retry')}</Button>}
          </AlertDescription>
        </Alert>}
        {id && !catalogError && <StorageCollectionPanel key={id} id={id} teams={teams}
          tab={requestedTab} grantWorkflow={grantWorkflow}
          onTabChange={next => {
            const params = new URLSearchParams(searchParams)
            if (next === 'access') params.set('tab', 'access')
            else { params.delete('tab'); params.delete('workflow') }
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
      </div>
    </main>
    {creating && <StorageCreateDialog teams={teams} teamsError={teamsError} onAccessChanged={refreshCatalog}
      onClose={() => setCreating(false)} onCreated={collection => {
        setCreating(false)
        refreshCatalog()
        navigate(storagePath(collection.id))
      }} />}
  </div>
}
