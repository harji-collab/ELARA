import { Plus, Search } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Button, Card, Empty, ErrorBox, Field, Input, Loading, Modal, PageHeader, Select, Table, Tabs, Textarea, useAct, useApi } from '@/components/ui'
import { api } from '@/lib/api'
import { useTenant } from '@/lib/tenant'
import { ago, inr, title } from '@/lib/utils'
import { UpgradeNote } from './Layout'

const STATUSES = ['new', 'contacted', 'qualified', 'site_visit', 'won', 'lost']

export default function Leads() {
  const { feature } = useTenant()
  const [status, setStatus] = useState('all')
  const [q, setQ] = useState('')
  const [edit, setEdit] = useState<any | null>(null)
  const leads = useApi<any[]>(feature('leads') ? '/api/leads' : null, { status, q })
  const team = useApi<any[]>(feature('leads') ? '/api/team' : null)
  const patch = useAct(({ id, ...body }: any) => api(`/api/leads/${id}`, { method: 'PATCH', body }), { invalidate: ['/api/leads', '/api/analytics'] })
  if (!feature('leads')) return <><PageHeader title="Leads" /><UpgradeNote feature="Lead management" /></>
  return (
    <div>
      <PageHeader title="Leads" desc="Every enquiry the agent qualifies lands here with budget, location and requirement.">
        <Button onClick={() => setEdit({})}><Plus className="h-4 w-4" />Add lead</Button>
      </PageHeader>
      <div className="mb-4 flex flex-wrap items-center gap-3">
        <Tabs value={status} onChange={setStatus} items={[{ id: 'all', label: 'All' }, ...STATUSES.map((s) => ({ id: s, label: title(s) }))]} />
        <div className="relative ml-auto w-full sm:w-64"><Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" /><Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search leads" className="pl-9" aria-label="Search leads" /></div>
      </div>
      <Card className="p-0">
        {leads.isLoading ? <Loading /> : leads.error ? <div className="p-4"><ErrorBox error={leads.error} /></div> : leads.data!.length === 0 ? <Empty title="No leads found" desc="Leads are created automatically when customers share what they are looking for." /> : (
          <Table head={['Customer', 'Requirement', 'Budget', 'Location', 'Status', 'Assigned to', 'Follow-up', '']}>
            {leads.data!.map((l) => (
              <tr key={l.id} className="transition hover:bg-white/[0.02]">
                <td className="td"><p className="font-medium text-slate-100">{l.name || '—'}</p><p className="text-xs text-slate-500">{l.phone}</p></td>
                <td className="td max-w-[220px]"><p>{l.bhk != null ? `${l.bhk} BHK · ` : ''}{l.intent !== 'unknown' ? title(l.intent) : 'Intent unknown'}</p><p className="truncate text-xs text-slate-500" title={l.requirements}>{l.requirements}</p></td>
                <td className="td whitespace-nowrap">{l.budget_max ? `${l.budget_min ? `${inr(l.budget_min)} – ` : 'up to '}${inr(l.budget_max)}` : '—'}</td>
                <td className="td">{l.location || '—'}</td>
                <td className="td"><Select aria-label="Lead status" value={l.status} onChange={(e) => patch.mutate({ id: l.id, status: e.target.value })} className="h-8 w-32 py-0 text-xs">{STATUSES.map((s) => <option key={s} value={s}>{title(s)}</option>)}</Select>
                  <p className="mt-1 text-[11px] text-slate-500">Score {l.score} · {l.source}</p></td>
                <td className="td"><Select aria-label="Assigned to" value={l.assigned_user_id ?? ''} onChange={(e) => patch.mutate({ id: l.id, assigned_user_id: e.target.value || null })} className="h-8 w-36 py-0 text-xs"><option value="">Unassigned</option>{team.data?.map((m) => <option key={m.id} value={m.id}>{m.full_name || m.email}</option>)}</Select></td>
                <td className="td"><input type="date" aria-label="Follow-up date" value={l.follow_up_date ?? ''} onChange={(e) => patch.mutate({ id: l.id, follow_up_date: e.target.value || null })} className="field h-8 w-36 py-0 text-xs" /></td>
                <td className="td whitespace-nowrap text-right"><span className="mr-3 text-[11px] text-slate-500">{ago(l.created_at)}</span>
                  {l.conversation_id && <Link to={`/app/conversations?c=${l.conversation_id}`} className="mr-3 text-xs text-brand-300 hover:text-brand-200">Chat</Link>}
                  <button onClick={() => setEdit(l)} className="text-xs text-slate-300 hover:text-white">Edit</button></td>
              </tr>
            ))}
          </Table>
        )}
      </Card>
      {edit && <LeadModal lead={edit} onClose={() => setEdit(null)} />}
    </div>
  )
}

function LeadModal({ lead, onClose }: { lead: any; onClose: () => void }) {
  const isNew = !lead.id
  const [f, setF] = useState({ name: lead.name ?? '', phone: lead.phone ?? '', intent: lead.intent ?? 'unknown', budget_max: lead.budget_max ?? '', location: lead.location ?? '', bhk: lead.bhk ?? '', requirements: lead.requirements ?? '' })
  const save = useAct(() => {
    const body: any = { ...f, budget_max: f.budget_max === '' ? null : Number(f.budget_max), bhk: f.bhk === '' ? null : Number(f.bhk), name: f.name || null, location: f.location || null, requirements: f.requirements || null }
    return isNew ? api('/api/leads', { body }) : api(`/api/leads/${lead.id}`, { method: 'PATCH', body })
  }, { invalidate: ['/api/leads', '/api/analytics'], success: isNew ? 'Lead added' : 'Lead updated', onDone: onClose })
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value })
  return (
    <Modal open onClose={onClose} title={isNew ? 'Add lead' : 'Edit lead'}>
      <form onSubmit={(e) => { e.preventDefault(); save.mutate(undefined) }} className="grid grid-cols-2 gap-4">
        <Field label="Name"><Input value={f.name} onChange={set('name')} maxLength={120} /></Field>
        <Field label="Phone (with country code)"><Input required value={f.phone} onChange={set('phone')} pattern="\+?\d{8,15}" placeholder="+919876543210" /></Field>
        <Field label="Intent"><Select value={f.intent} onChange={set('intent')}><option value="unknown">Unknown</option><option value="buy">Buy</option><option value="rent">Rent</option></Select></Field>
        <Field label="BHK"><Input type="number" min={0} max={20} value={f.bhk} onChange={set('bhk')} /></Field>
        <Field label="Max budget (₹)"><Input type="number" min={0} value={f.budget_max} onChange={set('budget_max')} placeholder="5000000" /></Field>
        <Field label="Preferred location"><Input value={f.location} onChange={set('location')} maxLength={120} /></Field>
        <Field label="Requirements" className="col-span-2"><Textarea value={f.requirements} onChange={set('requirements')} maxLength={1000} /></Field>
        <div className="col-span-2 flex items-center justify-between">
          {!isNew ? <Badge>Created {ago(lead.created_at)}</Badge> : <span />}
          <div className="flex gap-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" loading={save.isPending}>Save</Button></div>
        </div>
      </form>
    </Modal>
  )
}
