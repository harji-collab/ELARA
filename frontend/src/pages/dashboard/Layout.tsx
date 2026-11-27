import { BarChart3, Bell, BookOpen, Bot, Building2, CalendarDays, ChevronsUpDown, CreditCard, Home, LayoutDashboard, LogOut, Menu, MessagesSquare, Plug, Settings, ShieldCheck, Smartphone, UserRoundSearch, X } from 'lucide-react'
import { lazy, useState } from 'react'
import { Link, Navigate, NavLink, Route, Routes, useLocation } from 'react-router-dom'
import { Logo } from '@/components/Logo'
import { Badge, Button, Loading, SimNotice, useAct, useApi } from '@/components/ui'
import { api } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { useTenant } from '@/lib/tenant'
import { ago, cn, title } from '@/lib/utils'

const Overview = lazy(() => import('./Overview'))
const Conversations = lazy(() => import('./Conversations'))
const Leads = lazy(() => import('./Leads'))
const Appointments = lazy(() => import('./Appointments'))
const Properties = lazy(() => import('./Properties'))
const Knowledge = lazy(() => import('./Knowledge'))
const AgentConfig = lazy(() => import('./AgentConfig'))
const Integrations = lazy(() => import('./Integrations'))
const Analytics = lazy(() => import('./Analytics'))
const Billing = lazy(() => import('./Billing'))
const SettingsPage = lazy(() => import('./Settings'))
const Simulator = lazy(() => import('./Simulator'))

const NAV = [
  { to: '', label: 'Overview', icon: LayoutDashboard, end: true },
  { to: 'conversations', label: 'Conversations', icon: MessagesSquare },
  { to: 'leads', label: 'Leads', icon: UserRoundSearch },
  { to: 'appointments', label: 'Appointments', icon: CalendarDays },
  { to: 'properties', label: 'Properties', icon: Home },
  { to: 'knowledge', label: 'Knowledge base', icon: BookOpen },
  { to: 'agent', label: 'AI configuration', icon: Bot },
  { to: 'simulator', label: 'Test agent', icon: Smartphone },
  { to: 'integrations', label: 'Integrations', icon: Plug },
  { to: 'analytics', label: 'Analytics', icon: BarChart3 },
  { to: 'billing', label: 'Plan & usage', icon: CreditCard },
  { to: 'settings', label: 'Team & settings', icon: Settings },
]

export default function DashboardLayout() {
  const { me, tenant, tenantId, selectTenant, logout } = useAuth()
  const { info, isLoading } = useTenant()
  const [menu, setMenu] = useState(false)
  const [switcher, setSwitcher] = useState(false)
  const [bell, setBell] = useState(false)
  const loc = useLocation()
  const notes = useApi<any[]>(bell ? '/api/notifications' : null)
  const markRead = useAct(() => api('/api/notifications/read', { method: 'POST' }), { invalidate: ['/api/tenant', '/api/notifications'] })

  if (!me) return null
  if (!tenantId || !tenant) return <Navigate to={me.is_platform_admin && me.tenants.length === 0 ? '/admin' : '/onboarding'} replace />
  const u = info?.usage
  const side = (
    <div className="flex h-full flex-col">
      <div className="flex h-16 items-center px-5"><Logo to="/app" /></div>
      <div className="relative px-3">
        <button onClick={() => setSwitcher(!switcher)} aria-haspopup="listbox" aria-expanded={switcher}
          className="flex w-full items-center gap-2.5 rounded-xl border border-white/[0.07] bg-white/[0.03] px-3 py-2.5 text-left transition hover:bg-white/[0.06]">
          <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-brand-500/15 text-brand-300"><Building2 className="h-4 w-4" /></span>
          <span className="min-w-0 flex-1"><span className="block truncate text-sm font-medium text-white">{tenant.name}</span><span className="block text-[11px] text-slate-500">{title(tenant.role)}</span></span>
          <ChevronsUpDown className="h-4 w-4 text-slate-500" />
        </button>
        {switcher && (
          <div className="glass absolute inset-x-3 top-full z-30 mt-1 rounded-xl p-1 shadow-2xl" role="listbox">
            {me.tenants.map((t) => (
              <button key={t.id} role="option" aria-selected={t.id === tenantId} onClick={() => { selectTenant(t.id); setSwitcher(false) }}
                className={cn('flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm hover:bg-white/10', t.id === tenantId ? 'text-white' : 'text-slate-300')}>
                <span className="truncate">{t.name}</span>{t.status !== 'active' && <Badge tone="amber">{t.status}</Badge>}
              </button>
            ))}
            <Link to="/onboarding?new=1" onClick={() => setSwitcher(false)} className="block rounded-lg px-3 py-2 text-sm text-brand-300 hover:bg-white/10">+ Add another business</Link>
          </div>
        )}
      </div>
      <nav className="mt-4 flex-1 space-y-0.5 overflow-y-auto px-3" aria-label="Main">
        {NAV.map((n) => (
          <NavLink key={n.to} to={n.to} end={n.end} onClick={() => setMenu(false)}
            className={({ isActive }) => cn('flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition', isActive ? 'bg-gradient-to-r from-brand-500/20 to-violet-500/10 font-medium text-white' : 'text-slate-400 hover:bg-white/5 hover:text-slate-200')}>
            <n.icon className="h-4 w-4" />{n.label}
          </NavLink>
        ))}
        {me.is_platform_admin && <Link to="/admin" className="flex items-center gap-3 rounded-lg px-3 py-2 text-sm text-violet-300 hover:bg-white/5"><ShieldCheck className="h-4 w-4" />Platform admin</Link>}
      </nav>
      {u && (
        <Link to="billing" onClick={() => setMenu(false)} className="mx-3 mb-3 block rounded-xl border border-white/[0.07] bg-white/[0.03] p-3 transition hover:bg-white/[0.06]">
          <div className="flex items-center justify-between text-xs"><span className="font-medium text-slate-300">{u.plan.name} plan</span><span className="text-slate-500">{u.conversations_used}/{u.conversation_limit}</span></div>
          <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-white/10"><div className={cn('h-full rounded-full', u.percent >= 100 ? 'bg-rose-500' : u.percent >= 80 ? 'bg-amber-400' : 'bg-gradient-to-r from-brand-500 to-violet-500')} style={{ width: `${Math.min(100, u.percent)}%` }} /></div>
          <p className="mt-1.5 text-[11px] text-slate-500">WhatsApp conversations this month</p>
        </Link>
      )}
      <div className="flex items-center gap-2.5 border-t border-white/[0.07] p-3">
        <span className="flex h-8 w-8 items-center justify-center rounded-full bg-white/10 text-xs font-semibold text-white">{(me.full_name || me.email).slice(0, 1).toUpperCase()}</span>
        <span className="min-w-0 flex-1"><span className="block truncate text-xs font-medium text-slate-200">{me.full_name || 'Account'}</span><span className="block truncate text-[11px] text-slate-500">{me.email}</span></span>
        <button onClick={logout} title="Log out" aria-label="Log out" className="rounded-lg p-2 text-slate-400 hover:bg-white/10 hover:text-white"><LogOut className="h-4 w-4" /></button>
      </div>
    </div>
  )
  const banners = [info?.tenant.status === 'suspended', info?.tenant.status === 'onboarding', info?.llm.simulated, u && !u.entitled && info?.tenant.status !== 'suspended', u?.limit_reached].filter(Boolean).length
  const current = NAV.find((n) => (n.to ? loc.pathname.startsWith(`/app/${n.to}`) : loc.pathname === '/app' || loc.pathname === '/app/'))
  return (
    <div className="min-h-screen lg:pl-64">
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-64 border-r border-white/[0.07] bg-ink-900 lg:block">{side}</aside>
      {menu && <div className="fixed inset-0 z-50 lg:hidden"><div className="absolute inset-0 bg-black/60" onClick={() => setMenu(false)} /><aside className="absolute inset-y-0 left-0 w-72 border-r border-white/10 bg-ink-900">{side}<button onClick={() => setMenu(false)} aria-label="Close menu" className="absolute right-3 top-4 p-2 text-slate-400"><X className="h-5 w-5" /></button></aside></div>}
      <header className="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-white/[0.07] bg-ink-950/80 px-4 backdrop-blur-xl sm:px-6">
        <button onClick={() => setMenu(true)} aria-label="Open menu" className="rounded-lg p-2 text-slate-300 hover:bg-white/10 lg:hidden"><Menu className="h-5 w-5" /></button>
        <p className="text-sm font-medium text-slate-300">{current?.label}</p>
        <div className="ml-auto flex items-center gap-2">
          {info && (info.tenant.status === 'active'
            ? <Badge tone={info.config.ai_enabled ? 'green' : 'amber'}><span className={cn('h-1.5 w-1.5 rounded-full', info.config.ai_enabled ? 'animate-pulse-dot bg-emerald-400' : 'bg-amber-400')} />{info.config.ai_enabled ? 'Agent live' : 'Agent switched off'}</Badge>
            : <Badge tone={info.tenant.status === 'suspended' ? 'red' : 'amber'}>{info.tenant.status === 'suspended' ? 'Suspended' : 'Not activated'}</Badge>)}
          <div className="relative">
            <button onClick={() => setBell(!bell)} aria-label="Notifications" className="relative rounded-lg p-2 text-slate-300 hover:bg-white/10">
              <Bell className="h-4 w-4" />{!!info?.unread_notifications && <span className="absolute right-1 top-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-rose-500 px-1 text-[10px] font-semibold text-white">{Math.min(99, info.unread_notifications)}</span>}
            </button>
            {bell && (
              <div className="glass absolute right-0 top-full z-40 mt-2 w-[min(92vw,360px)] rounded-xl bg-ink-850/95 shadow-2xl">
                <div className="flex items-center justify-between border-b border-white/[0.07] px-4 py-3"><p className="text-sm font-semibold text-white">Notifications</p>
                  <button onClick={() => markRead.mutate(undefined)} className="text-xs text-brand-300 hover:text-brand-200">Mark all read</button></div>
                <div className="max-h-96 overflow-y-auto">
                  {notes.isLoading && <Loading />}
                  {notes.data?.length === 0 && <p className="px-4 py-8 text-center text-xs text-slate-500">No notifications yet.</p>}
                  {notes.data?.map((n) => (
                    <Link key={n.id} to={n.data?.conversation_id ? `conversations?c=${n.data.conversation_id}` : n.kind === 'appointment' ? 'appointments' : n.kind === 'support_access' ? 'settings?tab=support' : n.kind === 'usage_limit' ? 'billing' : 'leads'}
                      onClick={() => setBell(false)} className={cn('block border-b border-white/[0.05] px-4 py-3 transition hover:bg-white/5', !n.read && 'bg-brand-500/[0.06]')}>
                      <p className="text-sm text-slate-100">{n.title}</p>
                      {n.body && <p className="mt-0.5 line-clamp-2 text-xs text-slate-400">{n.body}</p>}
                      <p className="mt-1 text-[11px] text-slate-500">{ago(n.created_at)}</p>
                    </Link>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-[1400px] px-4 py-6 sm:px-6" style={{ ['--chrome' as any]: `${6.5 + (banners ? 1.25 + banners * 3.1 : 0)}rem` }}>
        <div className="mb-5 space-y-2 empty:hidden">
          {info?.tenant.status === 'suspended' && <SimNotice><b>This account is suspended.</b> {info.tenant.suspended_reason} The AI agent is not answering customers and changes are disabled. Contact platform support.</SimNotice>}
          {info?.tenant.status === 'onboarding' && <SimNotice><b>Your agent is not live yet.</b> It only answers in the simulator until you activate it. <Link to="/onboarding" className="font-semibold underline">Continue setup</Link></SimNotice>}
          {info?.llm.simulated && <SimNotice><b>Simulated AI mode.</b> No LLM API key is configured on the server, so a limited rule-based agent is answering. Add a Gemini key on the backend for real AI responses.</SimNotice>}
          {u && !u.entitled && info?.tenant.status !== 'suspended' && <SimNotice><b>Subscription inactive ({u.entitlement_reason.replace(/_/g, ' ')}).</b> The AI agent has stopped replying. <Link to="billing" className="font-semibold underline">View plans</Link></SimNotice>}
          {u?.limit_reached && <SimNotice><b>Monthly conversation limit reached.</b> New WhatsApp conversations are waiting for your team instead of the AI. <Link to="billing" className="font-semibold underline">Upgrade</Link></SimNotice>}
        </div>
        {isLoading ? <Loading /> : (
          <Routes>
            <Route index element={<Overview />} />
            <Route path="conversations" element={<Conversations />} />
            <Route path="leads" element={<Leads />} />
            <Route path="appointments" element={<Appointments />} />
            <Route path="properties" element={<Properties />} />
            <Route path="knowledge" element={<Knowledge />} />
            <Route path="agent" element={<AgentConfig />} />
            <Route path="simulator" element={<Simulator />} />
            <Route path="integrations" element={<Integrations />} />
            <Route path="analytics" element={<Analytics />} />
            <Route path="billing" element={<Billing />} />
            <Route path="settings" element={<SettingsPage />} />
            <Route path="*" element={<Navigate to="/app" replace />} />
          </Routes>
        )}
      </main>
    </div>
  )
}

export function UpgradeNote({ feature }: { feature: string }) {
  return (
    <div className="card flex flex-col items-center px-6 py-14 text-center">
      <span className="rounded-xl bg-violet-500/15 p-3 text-violet-300"><CreditCard className="h-5 w-5" /></span>
      <p className="mt-4 text-base font-semibold text-white">{feature} is not included in your current plan</p>
      <p className="mt-1 max-w-md text-sm text-slate-400">Upgrade to the Professional plan to unlock it. Your existing data is kept.</p>
      <Link to="/app/billing" className="mt-5"><Button>View plans</Button></Link>
    </div>
  )
}
