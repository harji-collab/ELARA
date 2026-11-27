import { Activity, AlertOctagon, Building2, CreditCard, Eye, LayoutDashboard, LogOut, ScrollText, ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import { Link, Navigate, NavLink, Route, Routes } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { AXIS, GRID, Legend, RankBars, SERIES, TIP } from '@/components/charts'
import { Logo } from '@/components/Logo'
import { Badge, Button, Card, Empty, Field, Input, Modal, PageHeader, Query, Select, Stat, StatusBadge, Table, Textarea, useAct, useApi } from '@/components/ui'
import { api } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { cn, day, num, title, when } from '@/lib/utils'

const NAV = [{ to: '', label: 'Overview', icon: LayoutDashboard, end: true }, { to: 'businesses', label: 'Businesses', icon: Building2 }, { to: 'plans', label: 'Plans & limits', icon: CreditCard },
  { to: 'health', label: 'System health', icon: Activity }, { to: 'errors', label: 'Errors', icon: AlertOctagon }, { to: 'audit', label: 'Audit log', icon: ScrollText }]

export default function AdminLayout() {
  const { me, logout } = useAuth()
  if (!me?.is_platform_admin) return <Navigate to="/app" replace />
  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-30 border-b border-white/[0.07] bg-ink-950/85 backdrop-blur-xl">
        <div className="mx-auto flex h-14 max-w-[1400px] items-center gap-4 px-4 sm:px-6">
          <Logo to="/admin" /><Badge tone="violet"><ShieldCheck className="h-3 w-3" />Platform admin</Badge>
          <div className="ml-auto flex items-center gap-3 text-sm text-slate-400">{me.tenants.length > 0 && <Link to="/app" className="hover:text-white">My business</Link>}<span className="hidden sm:inline">{me.email}</span>
            <button onClick={logout} aria-label="Log out" className="rounded-lg p-2 hover:bg-white/10 hover:text-white"><LogOut className="h-4 w-4" /></button></div>
        </div>
        <nav className="mx-auto flex max-w-[1400px] gap-1 overflow-x-auto px-4 sm:px-6" aria-label="Admin">
          {NAV.map((n) => <NavLink key={n.to} to={n.to} end={n.end} className={({ isActive }) => cn('flex items-center gap-2 whitespace-nowrap border-b-2 px-3 py-2.5 text-sm transition', isActive ? 'border-brand-500 text-white' : 'border-transparent text-slate-400 hover:text-slate-200')}><n.icon className="h-4 w-4" />{n.label}</NavLink>)}
        </nav>
      </header>
      <main className="mx-auto max-w-[1400px] px-4 py-6 sm:px-6">
        <Routes>
          <Route index element={<Overview />} /><Route path="businesses" element={<Businesses />} /><Route path="plans" element={<Plans />} />
          <Route path="health" element={<Health />} /><Route path="errors" element={<Errors />} /><Route path="audit" element={<Audit />} /><Route path="*" element={<Navigate to="/admin" replace />} />
        </Routes>
      </main>
    </div>
  )
}

function Overview() {
  const q = useApi<any>('/api/admin/overview', undefined, { refetchInterval: 30_000 })
  return (
    <div>
      <PageHeader title="Platform overview" desc="Aggregates across all businesses. Conversation contents are never shown here." />
      <Query q={q}>{(d) => (
        <div className="space-y-5">
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <Stat label="Registered businesses" value={num(d.businesses.total)} sub={`${d.businesses.active} active · ${d.businesses.onboarding} onboarding · ${d.businesses.suspended} suspended`} />
            <Stat label="Active subscriptions" value={num(d.businesses.paying)} sub={`${d.businesses.trialing} on trial · MRR ₹${num(d.mrr_inr)}`} tone="green" />
            <Stat label="Conversations" value={num(d.conversations_total)} sub={`${num(d.conversations_month)} this month · ${num(d.messages_total)} messages`} tone="violet" />
            <Stat label="Est. AI cost this month" value={`$${Number(d.ai_usage_month.cost).toFixed(2)}`} sub={`${num(d.ai_usage_month.llm_calls)} model calls · ${num(d.ai_usage_month.simulated_calls)} simulated`} tone="amber" />
          </div>
          <div className="grid gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
            <Card title="Last 30 days" action={<Legend items={[['Conversations', SERIES[0]], ['New businesses', SERIES[1]]]} />}>
              <div className="h-64"><ResponsiveContainer width="100%" height="100%">
                <BarChart data={d.daily} margin={{ left: -24, right: 8, top: 8 }} barGap={2}>
                  <CartesianGrid stroke={GRID} vertical={false} /><XAxis dataKey="day" tickFormatter={(v) => v.slice(5)} minTickGap={24} {...AXIS} /><YAxis allowDecimals={false} {...AXIS} /><Tooltip {...TIP} />
                  <Bar isAnimationActive={false} dataKey="conversations" name="Conversations" fill={SERIES[0]} radius={[4, 4, 0, 0]} maxBarSize={14} /><Bar isAnimationActive={false} dataKey="signups" name="New businesses" fill={SERIES[1]} radius={[4, 4, 0, 0]} maxBarSize={14} />
                </BarChart></ResponsiveContainer></div>
            </Card>
            <div className="space-y-5">
              <Card title="Businesses by plan"><RankBars rows={d.by_plan.map((p: any) => ({ label: title(p.plan_id), value: p.count }))} /></Card>
              <Card title="Onboarding progress" desc="Businesses not yet activated, by wizard step">
                {d.onboarding.length === 0 ? <p className="text-xs text-slate-500">No businesses are mid-onboarding.</p> : <RankBars color={SERIES[3]} rows={d.onboarding.map((o: any) => ({ label: `Step ${o.step} of 8`, value: o.count }))} />}
              </Card>
              <Card title="Errors, last 24 hours" action={<Link to="errors" className="text-xs text-brand-300">View</Link>}><p className={cn('text-3xl font-semibold', d.errors_24h ? 'text-rose-300' : 'text-emerald-300')}>{d.errors_24h}</p></Card>
            </div>
          </div>
        </div>)}</Query>
    </div>
  )
}

function Businesses() {
  const q = useApi<any[]>('/api/admin/tenants')
  const plans = useApi<any[]>('/api/admin/plans')
  const [edit, setEdit] = useState<any | null>(null)
  const [support, setSupport] = useState<any | null>(null)
  return (
    <div>
      <PageHeader title="Businesses" desc="Manage subscriptions, limits and account status." />
      <Card className="p-0">
        <Query q={q}>{(rows) => rows.length === 0 ? <Empty title="No businesses registered yet" /> : (
          <Table head={['Business', 'Status', 'Plan', 'Usage this month', 'AI cost', 'WhatsApp', 'Joined', '']}>
            {rows.map((t) => {
              const limit = t.usage_limit_override ?? t.monthly_conversation_limit
              return (
                <tr key={t.id}>
                  <td className="td"><p className="font-medium text-slate-100">{t.name}</p><p className="text-xs text-slate-500">{t.owner_email} · {title(t.industry)}</p></td>
                  <td className="td"><StatusBadge status={t.status} />{t.status === 'onboarding' && <p className="mt-1 text-[11px] text-slate-500">step {t.onboarding_step}/8</p>}{t.suspended_reason && <p className="mt-1 max-w-[160px] truncate text-[11px] text-rose-300" title={t.suspended_reason}>{t.suspended_reason}</p>}</td>
                  <td className="td"><p>{title(t.plan_id)}</p><StatusBadge status={t.subscription_status} />{t.subscription_status === 'trialing' && <p className="mt-1 text-[11px] text-slate-500">until {day(t.trial_ends_at)}</p>}</td>
                  <td className="td"><p className="tabular-nums">{num(t.conversations_month)} / {num(limit)}{t.usage_limit_override && <Badge className="ml-1.5">custom</Badge>}</p>
                    <div className="mt-1.5 h-1.5 w-28 rounded-full bg-white/10"><div className={cn('h-full rounded-full', t.conversations_month >= limit ? 'bg-rose-500' : 'bg-brand-500')} style={{ width: `${Math.min(100, (t.conversations_month / limit) * 100)}%` }} /></div></td>
                  <td className="td tabular-nums">${Number(t.cost_month_usd).toFixed(2)}</td>
                  <td className="td">{t.whatsapp_connected ? <Badge tone="green">connected</Badge> : <Badge>not connected</Badge>}</td>
                  <td className="td whitespace-nowrap text-xs text-slate-500">{day(t.created_at)}</td>
                  <td className="td whitespace-nowrap text-right"><Button size="sm" variant="secondary" onClick={() => setEdit(t)}>Manage</Button> <Button size="sm" variant="ghost" onClick={() => setSupport(t)} aria-label={`Support access for ${t.name}`}><Eye className="h-3.5 w-3.5" /></Button></td>
                </tr>)
            })}
          </Table>)}</Query>
      </Card>
      {edit && <ManageModal t={edit} plans={plans.data ?? []} onClose={() => setEdit(null)} />}
      {support && <SupportModal t={support} onClose={() => setSupport(null)} />}
    </div>
  )
}

function ManageModal({ t, plans, onClose }: { t: any; plans: any[]; onClose: () => void }) {
  const [f, setF] = useState({ plan_id: t.plan_id, subscription_status: t.subscription_status, usage_limit_override: t.usage_limit_override ?? '', suspended_reason: '', extend: '' })
  const inv = { invalidate: ['/api/admin'], onDone: onClose }
  const save = useAct(() => api(`/api/admin/tenants/${t.id}`, { method: 'PATCH', body: { plan_id: f.plan_id, subscription_status: f.subscription_status, usage_limit_override: f.usage_limit_override === '' ? 0 : Number(f.usage_limit_override), ...(f.extend ? { extend_trial_days: Number(f.extend) } : {}) } }), { ...inv, success: 'Business updated' })
  const status = useAct((body: any) => api(`/api/admin/tenants/${t.id}`, { method: 'PATCH', body }), { ...inv, success: 'Account status changed' })
  return (
    <Modal open onClose={onClose} title={`Manage ${t.name}`} wide>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Plan"><Select value={f.plan_id} onChange={(e) => setF({ ...f, plan_id: e.target.value })}>{plans.map((p) => <option key={p.id} value={p.id}>{p.name} — {num(p.monthly_conversation_limit)} conv/mo</option>)}</Select></Field>
        <Field label="Subscription status"><Select value={f.subscription_status} onChange={(e) => setF({ ...f, subscription_status: e.target.value })}>{['trialing', 'active', 'past_due', 'cancelled'].map((s) => <option key={s} value={s}>{title(s)}</option>)}</Select></Field>
        <Field label="Custom monthly conversation limit" hint="Leave empty to use the plan's limit."><Input type="number" min={0} value={f.usage_limit_override} onChange={(e) => setF({ ...f, usage_limit_override: e.target.value })} /></Field>
        <Field label="Restart trial for (days)" hint="Sets a new trial end date from today."><Input type="number" min={1} max={90} value={f.extend} onChange={(e) => setF({ ...f, extend: e.target.value })} /></Field>
      </div>
      <div className="mt-5 flex justify-end"><Button loading={save.isPending} onClick={() => save.mutate(undefined)}>Save changes</Button></div>
      <div className="mt-6 border-t border-white/[0.07] pt-5">
        <h3 className="text-sm font-semibold text-white">Account status</h3>
        {t.status === 'suspended' ? <div className="mt-3 flex items-center justify-between gap-3"><p className="text-sm text-slate-400">Suspended: {t.suspended_reason}</p><Button variant="secondary" loading={status.isPending} onClick={() => status.mutate({ status: 'active' })}>Reactivate</Button></div> : (
          <form onSubmit={(e) => { e.preventDefault(); status.mutate({ status: 'suspended', suspended_reason: f.suspended_reason }) }} className="mt-3 flex items-end gap-3">
            <Field label="Reason (shown to the business)" className="flex-1"><Input required minLength={3} maxLength={300} value={f.suspended_reason} onChange={(e) => setF({ ...f, suspended_reason: e.target.value })} /></Field>
            <Button type="submit" variant="danger" loading={status.isPending}>Suspend account</Button>
          </form>)}
        <p className="mt-2 text-xs text-slate-500">Suspension stops the AI agent and blocks changes. Data is kept. All admin actions are recorded in the audit log.</p>
      </div>
    </Modal>
  )
}

function SupportModal({ t, onClose }: { t: any; onClose: () => void }) {
  const grants = useApi<any[]>(`/api/admin/tenants/${t.id}/support-access`)
  const active = grants.data?.find((g) => g.status === 'approved' && new Date(g.expires_at) > new Date())
  const convs = useApi<any[]>(active ? `/api/admin/tenants/${t.id}/conversations` : null)
  const [reason, setReason] = useState('')
  const [open, setOpen] = useState<string | null>(null)
  const thread = useApi<any>(open ? `/api/admin/tenants/${t.id}/conversations/${open}` : null)
  const request = useAct(() => api(`/api/admin/tenants/${t.id}/support-access`, { body: { reason } }), { invalidate: ['/api/admin'], success: 'Request sent to the business owner', onDone: () => setReason('') })
  return (
    <Modal open onClose={onClose} title={`Support access — ${t.name}`} wide>
      <p className="text-sm text-slate-400">You cannot read this business's conversations unless its owner approves a request. Access is time-limited and every view is logged in their audit trail.</p>
      {active ? (
        <div className="mt-4">
          <Badge tone="green">Access approved until {when(active.expires_at)}</Badge>
          {open ? <div className="mt-3"><button onClick={() => setOpen(null)} className="text-xs text-brand-300">← Back to list</button>
            <div className="mt-2 max-h-80 space-y-1.5 overflow-y-auto rounded-xl border border-white/[0.07] p-3">{thread.data?.messages.map((m: any, i: number) => <p key={i} className="text-sm"><span className={cn('mr-2 text-[11px] font-semibold uppercase', m.direction === 'in' ? 'text-slate-500' : 'text-brand-300')}>{m.sender}</span><span className="whitespace-pre-wrap text-slate-200">{m.body}</span>{m.error && <span className="ml-2 text-xs text-rose-300">({m.error})</span>}</p>)}</div></div>
            : <ul className="mt-3 max-h-80 divide-y divide-white/[0.05] overflow-y-auto">{convs.data?.map((c) => <li key={c.id}><button onClick={() => setOpen(c.id)} className="flex w-full justify-between px-1 py-2 text-left text-sm hover:bg-white/5"><span className="text-slate-200">{c.customer_name || 'Customer'} · {c.channel}</span><span className="text-xs text-slate-500">{c.message_count} messages · {when(c.last_message_at)}</span></button></li>)}{convs.data?.length === 0 && <li className="py-4 text-center text-xs text-slate-500">No conversations.</li>}</ul>}
        </div>
      ) : (
        <form onSubmit={(e) => { e.preventDefault(); request.mutate(undefined) }} className="mt-4 space-y-3">
          <Field label="Why do you need access?" hint="The owner sees this reason."><Textarea required minLength={10} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} /></Field>
          <Button type="submit" loading={request.isPending}>Request access</Button>
        </form>)}
      {grants.data && grants.data.length > 0 && <div className="mt-5 border-t border-white/[0.07] pt-4"><p className="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500">Your requests</p>
        <ul className="space-y-1.5">{grants.data.map((g) => <li key={g.id} className="flex items-center justify-between gap-3 text-xs text-slate-400"><span className="truncate">{when(g.created_at)} — {g.reason}</span><StatusBadge status={g.status === 'approved' && new Date(g.expires_at) < new Date() ? 'expired' : g.status} /></li>)}</ul></div>}
    </Modal>
  )
}

function Plans() {
  const q = useApi<any[]>('/api/admin/plans')
  const [edit, setEdit] = useState<any | null>(null)
  const save = useAct(() => api(`/api/admin/plans/${edit.id}`, { method: 'PATCH', body: { price_inr: Number(edit.price_inr), monthly_conversation_limit: Number(edit.monthly_conversation_limit), max_staff: Number(edit.max_staff),
    max_whatsapp_numbers: Number(edit.max_whatsapp_numbers), max_documents: Number(edit.max_documents), razorpay_plan_id: edit.razorpay_plan_id || null } }), { invalidate: ['/api/admin'], success: 'Plan updated', onDone: () => setEdit(null) })
  const set = (k: string) => (e: any) => setEdit({ ...edit, [k]: e.target.value })
  return (
    <div>
      <PageHeader title="Plans & usage limits" desc="Limits apply immediately to every business on the plan unless it has a custom limit." />
      <Query q={q}>{(rows) => (
        <div className="grid gap-5 lg:grid-cols-3">{rows.map((p) => (
          <Card key={p.id} title={p.name} desc={`${p.tenants} business${p.tenants === 1 ? '' : 'es'}`} action={<Button size="sm" variant="secondary" onClick={() => setEdit(p)}>Edit</Button>}>
            <p className="text-3xl font-semibold text-white">₹{num(p.price_inr)}<span className="text-sm font-normal text-slate-400"> / month</span></p>
            <dl className="mt-4 space-y-2 text-sm">{[['Conversations / month', num(p.monthly_conversation_limit)], ['Team members', p.max_staff], ['WhatsApp numbers', p.max_whatsapp_numbers], ['Documents', p.max_documents], ['Razorpay plan ID', p.razorpay_plan_id || 'not set']]
              .map(([k, v]) => <div key={k} className="flex justify-between"><dt className="text-slate-400">{k}</dt><dd className="text-slate-100">{v}</dd></div>)}</dl>
            <div className="mt-4 flex flex-wrap gap-1.5">{Object.entries(p.features).map(([k, v]) => <Badge key={k} tone={v ? 'green' : 'gray'}>{v ? '✓' : '✕'} {title(k)}</Badge>)}</div>
          </Card>))}</div>)}</Query>
      {edit && <Modal open onClose={() => setEdit(null)} title={`Edit ${edit.name} plan`}>
        <form onSubmit={(e) => { e.preventDefault(); save.mutate(undefined) }} className="grid grid-cols-2 gap-4">
          <Field label="Price (₹ / month)"><Input required type="number" min={0} value={edit.price_inr} onChange={set('price_inr')} /></Field>
          <Field label="Conversations / month"><Input required type="number" min={1} value={edit.monthly_conversation_limit} onChange={set('monthly_conversation_limit')} /></Field>
          <Field label="Team members"><Input required type="number" min={1} value={edit.max_staff} onChange={set('max_staff')} /></Field>
          <Field label="WhatsApp numbers"><Input required type="number" min={1} value={edit.max_whatsapp_numbers} onChange={set('max_whatsapp_numbers')} /></Field>
          <Field label="Documents"><Input required type="number" min={0} value={edit.max_documents} onChange={set('max_documents')} /></Field>
          <Field label="Razorpay plan ID"><Input value={edit.razorpay_plan_id ?? ''} onChange={set('razorpay_plan_id')} placeholder="plan_…" /></Field>
          <div className="col-span-2 flex justify-end gap-2"><Button type="button" variant="secondary" onClick={() => setEdit(null)}>Cancel</Button><Button type="submit" loading={save.isPending}>Save</Button></div>
        </form></Modal>}
    </div>
  )
}

function Health() {
  const q = useApi<any>('/api/admin/health', undefined, { refetchInterval: 20_000 })
  const Row = ({ k, v, ok }: { k: string; v: string; ok?: boolean | null }) => <div className="flex items-center justify-between gap-3 border-b border-white/[0.05] py-2.5 text-sm last:border-0"><span className="text-slate-400">{k}</span>
    <span className="flex items-center gap-2 text-right text-slate-100">{v}{ok != null && <span className={cn('h-2 w-2 rounded-full', ok ? 'bg-emerald-400' : 'bg-amber-400')} />}</span></div>
  return (
    <div>
      <PageHeader title="System health" desc="Live checks, refreshed every 20 seconds." />
      <Query q={q}>{(d) => (
        <div className="grid gap-5 lg:grid-cols-2">
          {d.config_problems.length > 0 && <Card className="border-rose-500/30 lg:col-span-2" title="Configuration problems"><ul className="list-disc pl-5 text-sm text-rose-200">{d.config_problems.map((p: string) => <li key={p}>{p}</li>)}</ul></Card>}
          <Card title="Database"><Row k="Status" v={d.database.status} ok /><Row k="Version" v={String(d.database.version).split(' on ')[0]} /><Row k="Size" v={`${(d.database.bytes / 1048576).toFixed(1)} MB`} />
            <Row k="pgvector" v={d.database.pgvector ?? 'missing'} ok={!!d.database.pgvector} /><Row k="Connection pool" v={`${d.database.pool_available ?? '—'} free of ${d.database.pool_size ?? '—'}`} />
            <Row k="Row Level Security" v={d.row_level_security.ok ? 'Enabled on all tenant tables' : `Missing on: ${d.row_level_security.tables_without_rls.join(', ')}`} ok={d.row_level_security.ok} /></Card>
          <Card title="AI services"><Row k="LLM provider" v={d.llm.simulated ? 'Simulated (no API key)' : `${d.llm.provider} · ${d.llm.model}`} ok={!d.llm.simulated} /><Row k="Embeddings" v={d.embeddings.simulated ? 'Local keyword index' : d.embeddings.name} ok={!d.embeddings.simulated} />
            <Row k="Tool calls (24h)" v={`${num(d.tools_24h.total)} · ${num(d.tools_24h.not_ok)} not ok · avg ${d.tools_24h.avg_ms} ms`} ok={d.tools_24h.not_ok === 0} /><Row k="Documents failed to index" v={String(d.kb_failed_documents)} ok={d.kb_failed_documents === 0} /></Card>
          <Card title="WhatsApp platform"><Row k="Webhook verify token" v={d.whatsapp_platform.verify_token_set ? 'Set' : 'Not set'} ok={d.whatsapp_platform.verify_token_set} /><Row k="App secret (signature checks)" v={d.whatsapp_platform.app_secret_set ? 'Set' : 'Not set'} ok={d.whatsapp_platform.app_secret_set} />
            <Row k="Graph API version" v={d.whatsapp_platform.graph_version} /><Row k="Outbound messages (24h)" v={num(d.messages.outbound_24h)} /><Row k="Failed messages (24h)" v={num(d.messages.failed_messages_24h)} ok={d.messages.failed_messages_24h === 0} /></Card>
          <Card title="Platform"><Row k="Environment" v={d.environment} /><Row k="Authentication" v={d.auth_mode === 'supabase' ? 'Supabase Auth' : 'Local (development)'} ok={d.auth_mode === 'supabase'} />
            <Row k="Razorpay" v={d.razorpay.configured ? 'Configured' : 'Not configured'} ok={d.razorpay.configured} /><Row k="Razorpay webhook secret" v={d.razorpay.webhook_secret_set ? 'Set' : 'Not set'} ok={d.razorpay.webhook_secret_set} /></Card>
        </div>)}</Query>
    </div>
  )
}

function Errors() {
  const q = useApi<any[]>('/api/admin/errors', undefined, { refetchInterval: 20_000 })
  return (
    <div>
      <PageHeader title="Error monitoring" desc="Operational errors from the API, agent, tools and WhatsApp delivery. Kept for 90 days." />
      <Card className="p-0"><Query q={q}>{(rows) => rows.length === 0 ? <Empty title="No errors recorded" desc="Failures in message delivery, tools or the AI provider will appear here." /> : (
        <Table head={['When', 'Source', 'Business', 'Message', 'Detail']}>{rows.map((e) => (
          <tr key={e.id}><td className="td whitespace-nowrap text-xs text-slate-500">{when(e.created_at)}</td><td className="td"><Badge tone="red">{e.source}</Badge></td><td className="td text-xs">{e.tenant_name ?? '—'}</td>
            <td className="td">{e.message}</td><td className="td max-w-sm truncate font-mono text-[11px] text-slate-500" title={e.detail}>{e.detail}</td></tr>))}</Table>)}</Query></Card>
    </div>
  )
}

function Audit() {
  const q = useApi<any[]>('/api/admin/audit-logs')
  return (
    <div>
      <PageHeader title="Audit log" desc="Platform-admin actions, support-access events and security events across all businesses." />
      <Card className="p-0"><Query q={q}>{(rows) => (
        <Table head={['When', 'Action', 'By', 'Business', 'Details']} empty={rows.length === 0}>{rows.map((a) => (
          <tr key={a.id}><td className="td whitespace-nowrap text-xs text-slate-500">{when(a.created_at)}</td><td className="td font-mono text-xs text-slate-200">{a.action}</td><td className="td text-xs">{a.actor_email ?? a.actor_type}</td>
            <td className="td text-xs">{a.tenant_name ?? '—'}</td><td className="td max-w-sm truncate font-mono text-[11px] text-slate-500" title={JSON.stringify(a.meta)}>{a.action.startsWith('security.') ? '(content hidden)' : JSON.stringify(a.meta)}</td></tr>))}</Table>)}</Query></Card>
    </div>
  )
}
