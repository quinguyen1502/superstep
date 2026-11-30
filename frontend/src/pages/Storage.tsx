import { useCallback, useEffect, useState } from 'react'
import { FolderOpen, Plus, TriangleAlert } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { LanguageSwitcher } from '@/components/language-switcher'
import { Logo } from '@/components/logo'
import { StorageCollectionPanel } from '@/components/storage/storage-collection-panel'
import { StorageCreateDialog } from '@/components/storage/storage-create-dialog'
import { StudioResourceNav } from '@/components/studio-resource-nav'
import { ThemeToggle } from '@/components/theme-toggle'
import { UserMenu } from '@/components/user-menu'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Empty, EmptyContent, EmptyDescription, EmptyHeader, EmptyMedia, EmptyTitle } from '@/components/ui/empty'
import { Skeleton } from '@/components/ui/skeleton'
import { api, ApiError } from '@/lib/api'
import { type Team, type Teams } from '@/lib/rbac'
import { collectionsUrl, storagePath, type StorageCatalog } from '@/lib/storage'

export function StorageLibraryPage() {
  const { t } = useTranslation()
  const { id } = useParams()
  const navigate = useNavigate()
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
    <main className="grid w-full flex-1 max-md:content-start md:grid-cols-[15rem_minmax(0,1fr)]">
      <aside className="min-w-0 space-y-3 border-b bg-sidebar p-3 text-sidebar-foreground md:border-r md:border-b-0">
        <div className="flex items-center justify-between gap-2">
          <h1 className="text-sm font-semibold"><Link to="/storage">{t('storage.title')}</Link></h1>
          {catalog?.can_create && !!catalog.items.length && <Button variant="outline" size="icon" aria-label={t('storage.createCollection')}
            onClick={() => setCreating(true)}><Plus /></Button>}
        </div>
        <nav aria-label={t('storage.collections')} className="max-h-56 space-y-2 overflow-auto md:max-h-none">
          {!catalog && !catalogError && <div role="status" className="space-y-2">
            <span className="sr-only">{t('common.loading')}</span><Skeleton className="h-8 w-full" />
          </div>}
          {Array.from(groups, ([teamId, collections]) => <div key={teamId ?? 'personal'} className="grid gap-1">
            <p className="truncate px-2 text-xs font-medium text-muted-foreground">
              {teamId ? teams?.find(team => team.id === teamId)?.name ?? t('dataset.team') : t('dataset.personal')}
            </p>
            {collections.map(collection => <Button key={collection.id} asChild variant={collection.id === id ? 'secondary' : 'ghost'} className="min-w-0 justify-start">
              <Link to={storagePath(collection.id)} aria-current={collection.id === id ? 'page' : undefined}>
                <FolderOpen aria-hidden="true" /><span className="truncate">{collection.name}</span>
              </Link>
            </Button>)}
          </div>)}
          {catalog?.next_offset != null && <Button variant="outline" disabled={offset === catalog.next_offset}
            onClick={() => setOffset(catalog.next_offset!)}>{t('storage.moreCollections')}</Button>}
        </nav>
      </aside>
      <div className="min-w-0 p-4 md:p-6">
        {catalogError && <Alert variant={disabled ? 'warning' : 'destructive'}>
          <TriangleAlert />
          <AlertDescription>
            <span>{catalogError.message}</span>
            {!disabled && <Button variant="outline" onClick={refreshCatalog}>{t('common.retry')}</Button>}
          </AlertDescription>
        </Alert>}
        {id && !catalogError && <StorageCollectionPanel key={id} id={id} teams={teams} onCatalogChange={refreshCatalog} />}
        {!id && catalog && <Empty className="border border-dashed">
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
