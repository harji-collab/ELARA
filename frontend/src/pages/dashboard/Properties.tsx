import { ImageOff, Pencil, Plus, Search, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Badge, Button, Card, Empty, Field, Input, Modal, PageHeader, Query, Select, Switch, Textarea, useAct, useApi } from '@/components/ui'
import { api } from '@/lib/api'
import { useTenant } from '@/lib/tenant'
import { inr } from '@/lib/utils'

export default function Properties() {
  const { can } = useTenant()
  const [q, setQ] = useState('')
  const [edit, setEdit] = useState<any | null>(null)
  const list = useApi<any[]>('/api/properties', { q })
  const inv = { invalidate: ['/api/properties'] }
  const toggle = useAct((p: any) => api(`/api/properties/${p.id}`, { method: 'PUT', body: { ...p, available: !p.available } }), inv)
  const del = useAct((id: string) => api(`/api/properties/${id}`, { method: 'DELETE' }), { ...inv, success: 'Property deleted' })
  const manage = can('manage_agent')
  return (
    <div>
      <PageHeader title="Properties" desc="The agent can only talk about listings stored here that are marked available. It never makes up a property.">
        <div className="relative w-56"><Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" /><Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search" className="pl-9" aria-label="Search properties" /></div>
        {manage && <Button onClick={() => setEdit({})}><Plus className="h-4 w-4" />Add property</Button>}
      </PageHeader>
      <Query q={list}>{(rows) => rows.length === 0 ? <Card><Empty title="No properties yet" desc="Add your first listing so the agent has something to offer." action={manage && <Button onClick={() => setEdit({})}>Add property</Button>} /></Card> : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {rows.map((p) => (
            <article key={p.id} className="card flex flex-col overflow-hidden transition hover:border-white/15">
              <div className="relative h-36 bg-ink-800">
                {p.images?.[0] ? <img src={p.images[0]} alt={p.name} loading="lazy" className="h-full w-full object-cover" /> : <div className="flex h-full items-center justify-center text-slate-600"><ImageOff className="h-6 w-6" /></div>}
                <div className="absolute left-3 top-3 flex gap-1.5"><Badge className="bg-ink-950/80 backdrop-blur">{p.code}</Badge><Badge tone={p.listing_type === 'rent' ? 'violet' : 'blue'} className="bg-ink-950/80 backdrop-blur">{p.listing_type === 'rent' ? 'For rent' : 'For sale'}</Badge></div>
                {!p.available && <div className="absolute inset-0 flex items-center justify-center bg-ink-950/70"><Badge tone="red">Not available — hidden from agent</Badge></div>}
              </div>
              <div className="flex flex-1 flex-col p-4">
                <div className="flex items-start justify-between gap-2"><h3 className="text-sm font-semibold text-white">{p.name}</h3><p className="whitespace-nowrap text-sm font-semibold text-brand-300">{inr(p.price, p.listing_type === 'rent')}</p></div>
                <p className="mt-0.5 text-xs text-slate-400">{p.location}, {p.city} · {p.bhk} BHK{p.sqft ? ` · ${p.sqft} sqft` : ''}</p>
                <p className="mt-2 line-clamp-2 flex-1 text-xs text-slate-500">{p.description}</p>
                <div className="mt-3 flex items-center justify-between border-t border-white/[0.06] pt-3">
                  <span className="text-[11px] text-slate-500">{p.request_count} customer request{p.request_count === 1 ? '' : 's'} · {p.images?.length ?? 0} photo{p.images?.length === 1 ? '' : 's'}</span>
                  {manage && <span className="flex items-center gap-1">
                    <Switch checked={p.available} onChange={() => toggle.mutate(p)} label={`${p.name} available`} />
                    <button onClick={() => setEdit(p)} aria-label={`Edit ${p.name}`} className="rounded-md p-1.5 text-slate-400 hover:bg-white/10 hover:text-white"><Pencil className="h-3.5 w-3.5" /></button>
                    <button onClick={() => window.confirm(`Delete ${p.name}?`) && del.mutate(p.id)} aria-label={`Delete ${p.name}`} className="rounded-md p-1.5 text-slate-400 hover:bg-rose-500/20 hover:text-rose-300"><Trash2 className="h-3.5 w-3.5" /></button>
                  </span>}
                </div>
              </div>
            </article>
          ))}
        </div>
      )}</Query>
      {edit && <PropertyModal p={edit} onClose={() => setEdit(null)} />}
    </div>
  )
}

function PropertyModal({ p, onClose }: { p: any; onClose: () => void }) {
  const isNew = !p.id
  const [f, setF] = useState({ code: p.code ?? '', name: p.name ?? '', location: p.location ?? '', city: p.city ?? 'Chennai', listing_type: p.listing_type ?? 'sale', price: p.price ?? '', bhk: p.bhk ?? 2,
    sqft: p.sqft ?? '', amenities: (p.amenities ?? []).join(', '), description: p.description ?? '', available: p.available ?? true, images: (p.images ?? []).join('\n'), contact_name: p.contact_name ?? '', contact_phone: p.contact_phone ?? '' })
  const save = useAct(() => {
    const body = { ...f, code: f.code || null, price: Number(f.price), bhk: Number(f.bhk), sqft: f.sqft === '' ? null : Number(f.sqft), contact_name: f.contact_name || null, contact_phone: f.contact_phone || null,
      amenities: f.amenities.split(',').map((s: string) => s.trim()).filter(Boolean), images: f.images.split('\n').map((s: string) => s.trim()).filter(Boolean) }
    return isNew ? api('/api/properties', { body }) : api(`/api/properties/${p.id}`, { method: 'PUT', body })
  }, { invalidate: ['/api/properties'], success: isNew ? 'Property added' : 'Property saved', onDone: onClose })
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value })
  return (
    <Modal open onClose={onClose} title={isNew ? 'Add property' : `Edit ${p.code}`} wide>
      <form onSubmit={(e) => { e.preventDefault(); save.mutate(undefined) }} className="grid grid-cols-2 gap-4 sm:grid-cols-6">
        <Field label="Property name" className="col-span-2 sm:col-span-4"><Input required value={f.name} onChange={set('name')} maxLength={160} /></Field>
        <Field label="Code" hint={isNew ? 'Auto if empty' : undefined} className="col-span-2"><Input value={f.code} onChange={set('code')} placeholder="P-1012" pattern="[A-Za-z]{1,4}-\d{2,6}" /></Field>
        <Field label="Area / locality" className="col-span-1 sm:col-span-3"><Input required value={f.location} onChange={set('location')} placeholder="Velachery" /></Field>
        <Field label="City" className="col-span-1 sm:col-span-3"><Input required value={f.city} onChange={set('city')} /></Field>
        <Field label="Listing" className="sm:col-span-2"><Select value={f.listing_type} onChange={set('listing_type')}><option value="sale">For sale</option><option value="rent">For rent</option></Select></Field>
        <Field label={f.listing_type === 'rent' ? 'Rent / month (₹)' : 'Price (₹)'} className="sm:col-span-2"><Input required type="number" min={0} value={f.price} onChange={set('price')} placeholder="4800000" /></Field>
        <Field label="BHK" className="sm:col-span-1"><Input required type="number" min={0} max={20} value={f.bhk} onChange={set('bhk')} /></Field>
        <Field label="Sqft" className="sm:col-span-1"><Input type="number" min={0} value={f.sqft} onChange={set('sqft')} /></Field>
        <Field label="Amenities (comma separated)" className="col-span-2 sm:col-span-6"><Input value={f.amenities} onChange={set('amenities')} placeholder="Lift, Covered parking, Power backup" /></Field>
        <Field label="Description" className="col-span-2 sm:col-span-6"><Textarea value={f.description} onChange={set('description')} maxLength={4000} /></Field>
        <Field label="Photo links — one https:// URL per line" hint="Only these verified links are ever sent to customers." className="col-span-2 sm:col-span-6"><Textarea value={f.images} onChange={set('images')} placeholder="https://…" className="font-mono text-xs" /></Field>
        <Field label="Contact person" className="sm:col-span-3"><Input value={f.contact_name} onChange={set('contact_name')} /></Field>
        <Field label="Contact phone" className="sm:col-span-3"><Input value={f.contact_phone} onChange={set('contact_phone')} /></Field>
        <div className="col-span-2 flex items-center justify-between sm:col-span-6">
          <label className="flex items-center gap-2.5 text-sm text-slate-300"><Switch checked={f.available} onChange={(v) => setF({ ...f, available: v })} label="Available" />Available to customers</label>
          <div className="flex gap-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" loading={save.isPending}>Save</Button></div>
        </div>
      </form>
    </Modal>
  )
}
