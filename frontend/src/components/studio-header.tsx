import { Link } from 'react-router-dom'
import { LanguageSwitcher } from '@/components/language-switcher'
import { Logo } from '@/components/logo'
import { NotificationBell } from '@/components/notification-bell'
import { PendingBadge } from '@/components/pending-badge'
import { StudioResourceNav } from '@/components/studio-resource-nav'
import { ThemeToggle } from '@/components/theme-toggle'
import { UserMenu } from '@/components/user-menu'

/** Shared top bar for Studio pages: brand mark, optional resource navigation, and user utility controls. */
export function StudioHeader({ active }: { active?: 'workflows' | 'datasets' | 'storage' }) {
  return <header className="flex min-h-14 flex-wrap items-center gap-x-3 gap-y-2 border-b px-4 max-md:py-2.5 md:px-6">
    <Link to="/workflows"><Logo /></Link>
    {active && <StudioResourceNav active={active} />}
    <div className="ml-auto flex items-center gap-1">
      <PendingBadge />
      <NotificationBell />
      <LanguageSwitcher />
      <ThemeToggle />
      <UserMenu />
    </div>
  </header>
}
