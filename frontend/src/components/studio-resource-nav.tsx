import { useEffect, useState } from 'react'
import { Database, FolderOpen, Workflow } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router-dom'
import { Button } from '@/components/ui/button'
import { api } from '@/lib/api'
import { cn } from '@/lib/utils'

let storageEnabled: Promise<boolean> | undefined

export function StudioResourceNav({ active }: { active: 'workflows' | 'datasets' | 'storage' }) {
  const { t } = useTranslation()
  const [showStorage, setShowStorage] = useState(active === 'storage')
  useEffect(() => {
    let mounted = true
    storageEnabled ??= api<{ storage_enabled?: boolean }>('/api/health').then(data => !!data.storage_enabled).catch(() => {
      storageEnabled = undefined
      return false
    })
    void storageEnabled.then(enabled => { if (mounted) setShowStorage(enabled) })
    return () => { mounted = false }
  }, [])
  return <nav aria-label={t('dataset.navigation')} className={cn("flex flex-wrap items-center gap-1", showStorage && "max-md:order-last max-md:basis-full")}>
    <Button variant={active === 'workflows' ? 'secondary' : 'ghost'} asChild>
      <Link to="/workflows" aria-current={active === 'workflows' ? 'page' : undefined}><Workflow aria-hidden="true" />{t('list.title')}</Link>
    </Button>
    <Button variant={active === 'datasets' ? 'secondary' : 'ghost'} asChild>
      <Link to="/datasets" aria-current={active === 'datasets' ? 'page' : undefined}><Database aria-hidden="true" />{t('dataset.title')}</Link>
    </Button>
    {showStorage && <Button variant={active === 'storage' ? 'secondary' : 'ghost'} asChild>
      <Link to="/storage" aria-current={active === 'storage' ? 'page' : undefined}><FolderOpen aria-hidden="true" />{t('storage.title')}</Link>
    </Button>}
  </nav>
}
