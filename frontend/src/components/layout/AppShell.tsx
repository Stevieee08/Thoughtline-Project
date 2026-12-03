import { Bot, LayoutDashboard, LogOut, Menu, ScrollText, Settings, Ticket, Users, UserSquare2, X, LifeBuoy } from 'lucide-react'
import { useState } from 'react'
import { NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../../context/AuthContext'
import type { Role } from '../../types'

interface NavItem { to: string; label: string; Icon: typeof Ticket; roles?: Role[] }

const NAV: NavItem[] = [
  { to: '/', label: 'Dashboard', Icon: LayoutDashboard },
  { to: '/tickets', label: 'Support Requests', Icon: Ticket },
  { to: '/customers', label: 'Customers', Icon: UserSquare2 },
  { to: '/assistant', label: 'AI Assistant', Icon: Bot },
  { to: '/users', label: 'Team', Icon: Users, roles: ['manager', 'admin'] },
  { to: '/settings', label: 'SLA & Settings', Icon: Settings, roles: ['admin'] },
  { to: '/audit', label: 'Audit Log', Icon: ScrollText, roles: ['admin'] },
]

const ROLE_LABEL: Record<Role, string> = { agent: 'Support Agent', manager: 'Support Manager', admin: 'Administrator' }

export function AppShell() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const items = NAV.filter((n) => !n.roles || (user && n.roles.includes(user.role)))

  const handleLogout = async () => {
    await logout()
    navigate('/login', { replace: true })
  }

  const sidebar = (
    <nav aria-label="Main navigation" className="flex h-full flex-col bg-navy-900 text-slate-300">
      <div className="flex items-center gap-2 px-5 py-5 text-white">
        <LifeBuoy className="h-6 w-6 text-blue-400" aria-hidden />
        <span className="text-base font-semibold">Support Desk</span>
      </div>
      <ul className="flex-1 space-y-1 px-3">
        {items.map(({ to, label, Icon }) => (
          <li key={to}>
            <NavLink
              to={to}
              end={to === '/'}
              onClick={() => setOpen(false)}
              className={({ isActive }) =>
                `flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                  isActive ? 'bg-navy-700 text-white' : 'hover:bg-navy-800 hover:text-white'
                }`
              }
            >
              <Icon className="h-4 w-4" aria-hidden /> {label}
            </NavLink>
          </li>
        ))}
      </ul>
      <div className="border-t border-navy-700 p-4 text-xs text-slate-400">AI-assisted triage · decisions stay with you</div>
    </nav>
  )

  return (
    <div className="flex h-full">
      <aside className="hidden w-60 shrink-0 lg:block">{sidebar}</aside>
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-slate-900/50" onClick={() => setOpen(false)} />
          <aside className="absolute inset-y-0 left-0 w-64 shadow-xl">{sidebar}</aside>
        </div>
      )}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex h-14 shrink-0 items-center justify-between border-b border-slate-200 bg-white px-4 sm:px-6">
          <button className="rounded p-1.5 text-slate-600 hover:bg-slate-100 lg:hidden" aria-label={open ? 'Close menu' : 'Open menu'} onClick={() => setOpen((o) => !o)}>
            {open ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
          <div className="hidden lg:block" />
          <div className="flex items-center gap-3">
            <div className="text-right leading-tight">
              <div className="text-sm font-medium text-slate-900" data-testid="current-user">{user?.name}</div>
              <div className="text-xs text-slate-500">{user && ROLE_LABEL[user.role]}</div>
            </div>
            <button className="btn-secondary" onClick={handleLogout}>
              <LogOut className="h-4 w-4" aria-hidden /> Log out
            </button>
          </div>
        </header>
        <main className="flex-1 overflow-y-auto p-4 sm:p-6">
          <div className="mx-auto max-w-7xl">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  )
}
