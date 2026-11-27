import { Ban, Check, ChevronLeft, ChevronRight, Plus, X } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Button, Card, Empty, Field, Input, Modal, PageHeader, Query, Select, StatusBadge, Textarea, useAct, useApi } from '@/components/ui'
import { api } from '@/lib/api'
import { useTenant } from '@/lib/tenant'
import { cn, isoDate, time, title } from '@/lib/utils'
import { UpgradeNote } from './Layout'

const DOW = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const DOT: Record<string, string> = { confirmed: 'bg-emerald-400', pending_approval: 'bg-amber-400', completed: 'bg-brand-400', cancelled: 'bg-rose-400/60', blocked: 'bg-slate-500' }

export default function Appointments() {
  const { feature } = useTenant()
  const today = new Date()
  const [month, setMonth] = useState(new Date(today.getFullYear(), today.getMonth(), 1))
  const [sel, setSel] = useState(isoDate(today))
  const [modal, setModal] = useState<'new' | 'block' | null>(null)
  const range = useMemo(() => ({ start: isoDate(new Date(month.getFullYear(), month.getMonth(), -6)), end: isoDate(new Date(month.getFullYear(), month.getMonth() + 1, 7)) }), [month])
  const enabled = feature('appointments')
  const q = useApi<any[]>(enabled ? '/api/appointments' : null, range, { refetchInterval: 20_000 })
  const slots = useApi<{ slots: string[] }>(enabled ? '/api/appointments/slots' : null, { day: sel })
  const inv = { invalidate: ['/api/appointments', '/api/analytics'] }
  const patch = useAct(({ id, status }: { id: string; status: string }) => api(`/api/appointments/${id}`, { method: 'PATCH', body: { status } }), { ...inv, success: 'Appointment updated' })
  if (!enabled) return <><PageHeader title="Appointments" /><UpgradeNote feature="Appointment scheduling" /></>

  const first = (month.getDay() + 6) % 7
  const cells = Array.from({ length: 42 }, (_, i) => new Date(month.getFullYear(), month.getMonth(), i - first + 1))
  const byDay = (q.data ?? []).reduce<Record<string, any[]>>((m, a) => { const k = isoDate(new Date(a.starts_at)); (m[k] ||= []).push(a); return m }, {})
  const dayItems = byDay[sel] ?? []
  const pending = (q.data ?? []).filter((a) => a.status === 'pending_approval')
  return (
    <div>
      <PageHeader title="Appointments" desc="Site visits booked by the agent and your team. Slots follow your working hours.">
        <Button variant="secondary" onClick={() => setModal('block')}><Ban className="h-4 w-4" />Block a slot</Button>
        <Button onClick={() => setModal('new')}><Plus className="h-4 w-4" />New appointment</Button>
      </PageHeader>
      {pending.length > 0 && (
        <Card className="mb-5 border-amber-500/25" title={`${pending.length} booking${pending.length > 1 ? 's' : ''} waiting for your approval`} desc="The customer has been told the team will confirm.">
          <ul className="divide-y divide-white/[0.05]">{pending.map((a) => (
            <li key={a.id} className="flex flex-wrap items-center justify-between gap-3 py-2.5 text-sm">
              <span><b className="text-white">{a.customer_name}</b> <span className="text-slate-400">· {new Date(a.starts_at).toLocaleString('en-IN', { weekday: 'short', day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })}{a.property_name && ` · ${a.property_name}`}</span></span>
              <span className="flex gap-2"><Button size="sm" onClick={() => patch.mutate({ id: a.id, status: 'confirmed' })}><Check className="h-3.5 w-3.5" />Approve</Button><Button size="sm" variant="danger" onClick={() => patch.mutate({ id: a.id, status: 'cancelled' })}>Decline</Button></span>
            </li>))}</ul>
        </Card>
      )}
      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <Card>
          <div className="mb-4 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-white">{month.toLocaleString('en-IN', { month: 'long', year: 'numeric' })}</h3>
            <div className="flex gap-1">
              <Button size="sm" variant="ghost" aria-label="Previous month" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() - 1, 1))}><ChevronLeft className="h-4 w-4" /></Button>
              <Button size="sm" variant="secondary" onClick={() => { setMonth(new Date(today.getFullYear(), today.getMonth(), 1)); setSel(isoDate(today)) }}>Today</Button>
              <Button size="sm" variant="ghost" aria-label="Next month" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() + 1, 1))}><ChevronRight className="h-4 w-4" /></Button>
            </div>
          </div>
          <div className="grid grid-cols-7 gap-1 text-center text-[11px] font-medium uppercase tracking-wide text-slate-500">{DOW.map((d) => <div key={d} className="py-1">{d}</div>)}</div>
          <div className="grid grid-cols-7 gap-1">
            {cells.map((d) => {
              const k = isoDate(d), items = (byDay[k] ?? []).filter((a) => a.status !== 'cancelled'), inMonth = d.getMonth() === month.getMonth()
              return (
                <button key={k} onClick={() => setSel(k)} aria-label={`${d.toDateString()}, ${items.length} appointments`} aria-pressed={sel === k}
                  className={cn('flex h-16 flex-col rounded-lg border p-1.5 text-left transition sm:h-20', sel === k ? 'border-brand-500 bg-brand-500/10' : 'border-white/[0.05] hover:border-white/15', !inMonth && 'opacity-35')}>
                  <span className={cn('text-xs', k === isoDate(today) ? 'flex h-5 w-5 items-center justify-center rounded-full bg-brand-500 font-semibold text-white' : 'text-slate-300')}>{d.getDate()}</span>
                  <span className="mt-auto flex flex-wrap gap-0.5">{items.slice(0, 6).map((a) => <span key={a.id} className={cn('h-1.5 w-1.5 rounded-full', DOT[a.status])} />)}</span>
                  {items.length > 0 && <span className="hidden text-[10px] text-slate-400 sm:block">{items.length} booked</span>}
                </button>
              )
            })}
          </div>
          <div className="mt-4 flex flex-wrap gap-4 text-[11px] text-slate-400">{Object.entries(DOT).filter(([k]) => k !== 'cancelled').map(([k, c]) => <span key={k} className="flex items-center gap-1.5"><span className={cn('h-2 w-2 rounded-full', c)} />{title(k)}</span>)}</div>
        </Card>
        <div className="space-y-5">
          <Card title={new Date(`${sel}T00:00`).toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long' })} desc={`${dayItems.length} appointment${dayItems.length === 1 ? '' : 's'}`}>
            <Query q={q}>{() => dayItems.length === 0 ? <Empty title="Nothing scheduled" /> : (
              <ul className="space-y-2">{dayItems.map((a) => (
                <li key={a.id} className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-3">
                  <div className="flex items-start justify-between gap-2">
                    <div><p className="text-sm font-medium text-white">{time(a.starts_at)} · {a.customer_name}</p>
                      <p className="mt-0.5 text-xs text-slate-400">{a.status === 'blocked' ? a.notes : <>{title(a.type)}{a.property_name && ` · ${a.property_name}`}{a.customer_phone && ` · ${a.customer_phone}`}</>}</p>
                      {a.status !== 'blocked' && <p className="mt-0.5 text-[11px] text-slate-500">Booked by {a.created_by} · Ref {a.id.slice(0, 8).toUpperCase()}</p>}</div>
                    <StatusBadge status={a.status} />
                  </div>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {a.status === 'pending_approval' && <Button size="sm" onClick={() => patch.mutate({ id: a.id, status: 'confirmed' })}>Approve</Button>}
                    {a.status === 'confirmed' && <Button size="sm" variant="secondary" onClick={() => patch.mutate({ id: a.id, status: 'completed' })}>Mark completed</Button>}
                    {['pending_approval', 'confirmed'].includes(a.status) && <Button size="sm" variant="danger" onClick={() => patch.mutate({ id: a.id, status: 'cancelled' })}><X className="h-3.5 w-3.5" />Cancel</Button>}
                    {a.status === 'blocked' && <Button size="sm" variant="secondary" onClick={() => patch.mutate({ id: a.id, status: 'cancelled' })}>Unblock</Button>}
                  </div>
                </li>))}</ul>
            )}</Query>
          </Card>
          <Card title="Free slots this day" desc="What the agent can offer customers right now">
            {slots.data?.slots.length ? <div className="flex flex-wrap gap-1.5">{slots.data.slots.map((s) => <span key={s} className="rounded-lg border border-emerald-500/25 bg-emerald-500/10 px-2.5 py-1 text-xs text-emerald-200">{time(s)}</span>)}</div>
              : <p className="text-xs text-slate-500">No free slots (closed, fully booked or in the past).</p>}
          </Card>
        </div>
      </div>
      {modal && <SlotModal mode={modal} day={sel} onClose={() => setModal(null)} />}
    </div>
  )
}

function SlotModal({ mode, day, onClose }: { mode: 'new' | 'block'; day: string; onClose: () => void }) {
  const [d, setD] = useState(day)
  const slots = useApi<{ slots: string[] }>('/api/appointments/slots', { day: d })
  const props = useApi<any[]>(mode === 'new' ? '/api/properties' : null)
  const [f, setF] = useState({ starts_at: '', customer_name: '', customer_phone: '', type: 'site_visit', property_id: '', notes: '' })
  const save = useAct(() => mode === 'block' ? api('/api/appointments/block', { body: { starts_at: f.starts_at, notes: f.notes || null } })
    : api('/api/appointments', { body: { ...f, property_id: f.property_id || null, notes: f.notes || null } }),
    { invalidate: ['/api/appointments', '/api/analytics'], success: mode === 'block' ? 'Slot blocked' : 'Appointment booked', onDone: onClose })
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value })
  return (
    <Modal open onClose={onClose} title={mode === 'block' ? 'Block a time slot' : 'New appointment'}>
      <form onSubmit={(e) => { e.preventDefault(); save.mutate(undefined) }} className="grid grid-cols-2 gap-4">
        <Field label="Date"><Input type="date" required min={isoDate(new Date())} value={d} onChange={(e) => { setD(e.target.value); setF({ ...f, starts_at: '' }) }} /></Field>
        <Field label="Time slot"><Select required value={f.starts_at} onChange={set('starts_at')}><option value="">{slots.isLoading ? 'Loading…' : slots.data?.slots.length ? 'Choose…' : 'No free slots'}</option>{slots.data?.slots.map((s) => <option key={s} value={s}>{time(s)}</option>)}</Select></Field>
        {mode === 'new' && <>
          <Field label="Customer name"><Input required value={f.customer_name} onChange={set('customer_name')} maxLength={120} /></Field>
          <Field label="Phone"><Input required value={f.customer_phone} onChange={set('customer_phone')} pattern="\+?\d{8,15}" placeholder="+919876543210" /></Field>
          <Field label="Type"><Select value={f.type} onChange={set('type')}><option value="site_visit">Site visit</option><option value="call">Call</option><option value="office_meeting">Office meeting</option></Select></Field>
          <Field label="Property"><Select value={f.property_id} onChange={set('property_id')}><option value="">None</option>{props.data?.map((p) => <option key={p.id} value={p.id}>{p.code} · {p.name}</option>)}</Select></Field>
        </>}
        <Field label={mode === 'block' ? 'Reason' : 'Notes'} className="col-span-2"><Textarea value={f.notes} onChange={set('notes')} maxLength={200} /></Field>
        <div className="col-span-2 flex justify-end gap-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" loading={save.isPending} disabled={!f.starts_at}>{mode === 'block' ? 'Block slot' : 'Book'}</Button></div>
      </form>
    </Modal>
  )
}
