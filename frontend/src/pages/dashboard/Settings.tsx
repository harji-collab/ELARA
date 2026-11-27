import { ShieldCheck, Trash2, UserPlus } from 'lucide-react'
import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ProfileForm } from '@/components/ProfileForm'
import { Badge, Button, Card, Empty, Field, Input, Modal, PageHeader, Query, Select, StatusBadge, Table, Tabs, useAct, useApi } from '@/components/ui'
import { api } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { useTenant } from '@/lib/tenant'
import { day, title, when } from '@/lib/utils'

type Tab = 'profile' | 'team' | 'privacy' | 'support' | 'audit'
const ROLE_HELP: Record<string, string> = { owner: 'Everything, including billing', admin: 'Everything except billing', agent_manager: 'AI settings, knowledge, properties, chats', support_staff: 'Chats, leads and appointments' }

export default function SettingsPage() {
  const { can } = useTenant()
  const [params, setParams] = useSearchParams()
  const tab = (params.get('tab') as Tab) || 'profile'
  const items: { id: Tab; label: string }[] = [{ id: 'profile', label: 'Business profile' }, { id: 'team', label: 'Team' },
    ...(can('manage_team') ? [{ id: 'privacy' as Tab, label: 'Privacy & data' }, { id: 'support' as Tab, label: 'Support access' }, { id: 'audit' as Tab, label: 'Audit log' }] : [])]
  return (
    <div>
      <PageHeader title="Team & settings" />
      <div className="mb-5"><Tabs value={tab} onChange={(t) => setParams({ tab: t })} items={items} /></div>
      {tab === 'profile' && <Card title="Business profile" desc="These details are indexed so the agent can answer address, phone and timing questions."><ProfileForm /></Card>}
      {tab === 'team' && <Team />}
      {tab === 'privacy' && <Privacy />}
      {tab === 'support' && <Support />}
      {tab === 'audit' && <Audit />}
    </div>
  )
}

function Team() {
  const { can, info } = useTenant()
  const { me } = useAuth()
  const q = useApi<any[]>('/api/team')
  const [open, setOpen] = useState(false)
  const [f, setF] = useState({ email: '', full_name: '', role: 'support_staff', password: '' })
  const inv = { invalidate: ['/api/team', '/api/tenant'] }
  const add = useAct(() => api('/api/team', { body: { ...f, password: f.password || null } }), { ...inv, success: 'Team member added', onDone: () => { setOpen(false); setF({ email: '', full_name: '', role: 'support_staff', password: '' }) } })
  const role = useAct(({ id, role }: any) => api(`/api/team/${id}`, { method: 'PATCH', body: { role } }), { ...inv, success: 'Role updated' })
  const remove = useAct((id: string) => api(`/api/team/${id}`, { method: 'DELETE' }), { ...inv, success: 'Removed from team' })
  const manage = can('manage_team')
  return (
    <Card title="Team members" desc={info ? `${info.usage.staff_count} of ${info.usage.plan.max_staff} seats used on the ${info.usage.plan.name} plan` : undefined} className="p-0 [&>div:first-child]:px-5 [&>div:first-child]:pt-5"
      action={manage && <Button size="sm" onClick={() => setOpen(true)}><UserPlus className="h-3.5 w-3.5" />Add member</Button>}>
      <Query q={q}>{(rows) => (
        <Table head={['Member', 'Role', 'Access', 'Joined', '']}>
          {rows.map((m) => (
            <tr key={m.id}>
              <td className="td"><p className="font-medium text-slate-100">{m.full_name || '—'} {m.id === me?.id && <Badge>you</Badge>}</p><p className="text-xs text-slate-500">{m.email}</p></td>
              <td className="td">{manage && m.role !== 'owner' && m.id !== me?.id ? <Select aria-label="Role" value={m.role} onChange={(e) => role.mutate({ id: m.id, role: e.target.value })} className="h-8 w-40 py-0 text-xs">{['admin', 'agent_manager', 'support_staff'].map((r) => <option key={r} value={r}>{title(r)}</option>)}</Select> : <Badge tone={m.role === 'owner' ? 'violet' : 'gray'}>{title(m.role)}</Badge>}</td>
              <td className="td text-xs text-slate-400">{ROLE_HELP[m.role]}</td>
              <td className="td text-xs text-slate-500">{day(m.created_at)}</td>
              <td className="td text-right">{manage && m.role !== 'owner' && m.id !== me?.id && <button onClick={() => window.confirm(`Remove ${m.email} from the team?`) && remove.mutate(m.id)} aria-label={`Remove ${m.email}`} className="rounded-md p-1.5 text-slate-400 hover:bg-rose-500/20 hover:text-rose-300"><Trash2 className="h-3.5 w-3.5" /></button>}</td>
            </tr>))}
        </Table>)}</Query>
      <Modal open={open} onClose={() => setOpen(false)} title="Add a team member">
        <form onSubmit={(e) => { e.preventDefault(); add.mutate(undefined) }} className="space-y-4">
          <Field label="Email"><Input required type="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} /></Field>
          <Field label="Name"><Input value={f.full_name} onChange={(e) => setF({ ...f, full_name: e.target.value })} maxLength={120} /></Field>
          <Field label="Role" hint={ROLE_HELP[f.role]}><Select value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}>{['admin', 'agent_manager', 'support_staff'].map((r) => <option key={r} value={r}>{title(r)}</option>)}</Select></Field>
          <Field label="Temporary password" hint="Needed only if this person has no account yet. Share it with them securely."><Input type="password" minLength={8} autoComplete="new-password" value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} /></Field>
          <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={() => setOpen(false)}>Cancel</Button><Button type="submit" loading={add.isPending}>Add member</Button></div>
        </form>
      </Modal>
    </Card>
  )
}

function Privacy() {
  const { info, can } = useTenant()
  const [days, setDays] = useState(String(info?.tenant.data_retention_days ?? 365))
  const save = useAct(() => api('/api/tenant', { method: 'PATCH', body: { data_retention_days: Number(days) } }), { invalidate: ['/api/tenant'], success: 'Retention period updated' })
  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <Card title="Conversation retention" desc="Conversations with no activity for longer than this are permanently deleted every day, along with customers who have no remaining records.">
        <form onSubmit={(e) => { e.preventDefault(); save.mutate(undefined) }} className="flex items-end gap-3">
          <Field label="Keep conversations for" className="flex-1"><Select disabled={!can('manage_data')} value={days} onChange={(e) => setDays(e.target.value)}>{[30, 90, 180, 365, 730, 1095].map((d) => <option key={d} value={d}>{d} days{d >= 365 ? ` (${d / 365} year${d > 365 ? 's' : ''})` : ''}</option>)}</Select></Field>
          {can('manage_data') && <Button type="submit" loading={save.isPending}>Save</Button>}
        </form>
      </Card>
      <Card title="Individual customer requests" desc="Handle a customer's request to access or erase their personal data.">
        <ul className="space-y-2 text-sm text-slate-300">
          <li>• <b>Erase:</b> open the customer's chat in Conversations and choose “Delete customer data”. Their profile, messages, leads and appointments are removed.</li>
          <li>• <b>Opt-out:</b> customers who send STOP are never messaged again until they send START.</li>
          <li>• <b>Export:</b> available to owners and admins through the API (<code className="rounded bg-white/10 px-1 text-xs">GET /api/customers/&#123;id&#125;/export</code>).</li>
        </ul>
      </Card>
    </div>
  )
}

function Support() {
  const { can } = useTenant()
  const q = useApi<any[]>('/api/support-access')
  const decide = useAct(({ id, approve }: any) => api(`/api/support-access/${id}/decide`, { body: { approve, hours: 24 } }), { invalidate: ['/api/support-access'], success: 'Decision recorded' })
  return (
    <Card title="Platform support access" desc="Platform staff cannot read your conversations. If they need to investigate a problem they must ask here, and access ends automatically." className="p-0 [&>div:first-child]:px-5 [&>div:first-child]:pt-5">
      <Query q={q}>{(rows) => rows.length === 0 ? <Empty icon={<ShieldCheck className="h-5 w-5" />} title="No access requests" desc="Nobody outside your team has asked to view your data." /> : (
        <Table head={['Requested', 'Reason', 'Status', 'Expires', '']}>
          {rows.map((g) => (
            <tr key={g.id}><td className="td whitespace-nowrap text-xs">{when(g.created_at)}</td><td className="td">{g.reason}</td><td className="td"><StatusBadge status={g.status === 'approved' && new Date(g.expires_at) < new Date() ? 'expired' : g.status} /></td>
              <td className="td whitespace-nowrap text-xs text-slate-500">{g.expires_at ? when(g.expires_at) : '—'}</td>
              <td className="td whitespace-nowrap text-right">{can('approve_support') ? <>
                {g.status === 'requested' && <><Button size="sm" onClick={() => decide.mutate({ id: g.id, approve: true })}>Approve 24h</Button> <Button size="sm" variant="danger" onClick={() => decide.mutate({ id: g.id, approve: false })}>Deny</Button></>}
                {g.status === 'approved' && new Date(g.expires_at) > new Date() && <Button size="sm" variant="danger" onClick={() => decide.mutate({ id: g.id, approve: false })}>Revoke now</Button>}
              </> : g.status === 'requested' && <span className="text-xs text-slate-500">Owner must decide</span>}</td></tr>))}
        </Table>)}</Query>
    </Card>
  )
}

function Audit() {
  const q = useApi<any[]>('/api/audit-logs')
  return (
    <Card title="Audit log" desc="Who did what in this workspace. Entries cannot be edited or deleted." className="p-0 [&>div:first-child]:px-5 [&>div:first-child]:pt-5">
      <Query q={q}>{(rows) => (
        <Table head={['When', 'Action', 'By', 'Details']} empty={rows.length === 0}>
          {rows.map((a) => (
            <tr key={a.id}><td className="td whitespace-nowrap text-xs text-slate-500">{when(a.created_at)}</td><td className="td font-mono text-xs text-slate-200">{a.action}</td>
              <td className="td text-xs">{a.actor_email ?? <Badge tone={a.actor_type === 'platform_admin' ? 'amber' : 'gray'}>{a.actor_type.replace('_', ' ')}</Badge>}</td>
              <td className="td max-w-xs truncate font-mono text-[11px] text-slate-500" title={JSON.stringify(a.meta)}>{Object.keys(a.meta || {}).length ? JSON.stringify(a.meta) : a.target ?? ''}</td></tr>))}
        </Table>)}</Query>
    </Card>
  )
}
