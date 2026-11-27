import { useState } from 'react'
import { api } from '@/lib/api'
import { useTenant } from '@/lib/tenant'
import { Button, Field, Input, Textarea, useAct } from './ui'

export function ProfileForm({ onSaved, submitLabel = 'Save profile' }: { onSaved?: () => void; submitLabel?: string }) {
  const { info, can } = useTenant()
  const p = info?.tenant.profile ?? {}
  const [f, setF] = useState({ name: info?.tenant.name ?? '', description: p.description ?? '', address: p.address ?? '', city: p.city ?? '', phone: p.phone ?? '', email: p.email ?? '', website: p.website ?? '' })
  const save = useAct(() => { const { name, ...profile } = f; return api('/api/tenant', { method: 'PATCH', body: { name, profile } }) }, { invalidate: ['/api/tenant', '/api/kb'], success: 'Business profile saved. The agent will use the new details.', onDone: onSaved })
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value })
  const ro = !can('manage_agent')
  return (
    <form onSubmit={(e) => { e.preventDefault(); save.mutate(undefined) }}>
      <fieldset disabled={ro} className="grid gap-4 sm:grid-cols-2">
        <Field label="Business name"><Input required minLength={2} maxLength={120} value={f.name} onChange={set('name')} /></Field>
        <Field label="City"><Input value={f.city} onChange={set('city')} placeholder="Chennai" /></Field>
        <Field label="About the business" className="sm:col-span-2"><Textarea value={f.description} onChange={set('description')} maxLength={1000} placeholder="Residential sales and rentals across Chennai since 2012." /></Field>
        <Field label="Office address" className="sm:col-span-2"><Input value={f.address} onChange={set('address')} maxLength={300} /></Field>
        <Field label="Phone customers can call"><Input value={f.phone} onChange={set('phone')} /></Field>
        <Field label="Email"><Input type="email" value={f.email} onChange={set('email')} /></Field>
        <Field label="Website" className="sm:col-span-2"><Input value={f.website} onChange={set('website')} placeholder="https://" /></Field>
      </fieldset>
      {!ro && <div className="mt-5 flex justify-end"><Button type="submit" loading={save.isPending}>{submitLabel}</Button></div>}
    </form>
  )
}
