import { useEffect, useState } from 'react'
import { Badge, Button, Card, Field, Input, PageHeader, Query, Select, Switch, Textarea, useAct, useApi } from '@/components/ui'
import { api } from '@/lib/api'
import { useTenant } from '@/lib/tenant'
import { title } from '@/lib/utils'

const DAYS: [string, string][] = [['mon', 'Monday'], ['tue', 'Tuesday'], ['wed', 'Wednesday'], ['thu', 'Thursday'], ['fri', 'Friday'], ['sat', 'Saturday'], ['sun', 'Sunday']]
const LANGS: [string, string][] = [['ta', 'Tamil (தமிழ்)'], ['tanglish', 'Tanglish'], ['en', 'English']]

export default function AgentConfig({ embedded, onSaved }: { embedded?: boolean; onSaved?: () => void }) {
  const { can } = useTenant()
  const q = useApi<any>('/api/agent-config')
  const [f, setF] = useState<any>(null)
  useEffect(() => { if (q.data && !f) setF({ ...q.data.config, keywords: (q.data.config.escalation_rules?.keywords ?? []).join(', '), max_ai_turns: q.data.config.escalation_rules?.max_ai_turns ?? 30 }) }, [q.data, f])
  const save = useAct(() => api('/api/agent-config', { method: 'PUT', body: {
    agent_name: f.agent_name, business_description: f.business_description, personality: f.personality, greeting: f.greeting, languages: f.languages, response_style: f.response_style,
    operating_hours: f.operating_hours, slot_minutes: Number(f.slot_minutes), allowed_tools: f.allowed_tools, knowledge_enabled: f.knowledge_enabled, require_booking_approval: f.require_booking_approval,
    ai_enabled: f.ai_enabled, session_timeout_hours: Number(f.session_timeout_hours), memory_messages: Number(f.memory_messages),
    escalation_rules: { keywords: f.keywords.split(',').map((s: string) => s.trim()).filter(Boolean), max_ai_turns: Number(f.max_ai_turns), on_low_confidence: true } } }),
    { invalidate: ['/api/agent-config', '/api/tenant', '/api/appointments'], success: 'Agent configuration saved', onDone: onSaved })
  const ro = !can('manage_agent')
  const set = (k: string) => (e: any) => setF({ ...f, [k]: e.target.value })
  const toggleIn = (k: string, v: string) => setF({ ...f, [k]: f[k].includes(v) ? f[k].filter((x: string) => x !== v) : [...f[k], v] })
  return (
    <div>
      {!embedded && <PageHeader title="AI configuration" desc="Shape how your agent introduces itself, speaks and decides when to bring in a person." />}
      <Query q={q}>{(d) => !f ? null : (
        <form onSubmit={(e) => { e.preventDefault(); save.mutate(undefined) }} className="space-y-5">
          <fieldset disabled={ro} className="grid gap-5 xl:grid-cols-2">
            <Card title="Identity & voice">
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Agent name"><Input required maxLength={40} value={f.agent_name} onChange={set('agent_name')} /></Field>
                <Field label="Response style"><Select value={f.response_style} onChange={set('response_style')}>{['concise', 'detailed', 'friendly', 'formal'].map((s) => <option key={s} value={s}>{title(s)}</option>)}</Select></Field>
                <Field label="Business description" hint="One or two lines the agent uses to describe you." className="sm:col-span-2"><Textarea maxLength={2000} value={f.business_description} onChange={set('business_description')} /></Field>
                <Field label="Personality" className="sm:col-span-2"><Textarea maxLength={600} value={f.personality} onChange={set('personality')} /></Field>
                <Field label="Greeting message" hint="Sent when a customer says hello." className="sm:col-span-2"><Textarea required maxLength={500} value={f.greeting} onChange={set('greeting')} /></Field>
                <div className="sm:col-span-2"><span className="label">Supported languages</span>
                  <div className="flex flex-wrap gap-2">{LANGS.map(([id, label]) => (
                    <button type="button" key={id} aria-pressed={f.languages.includes(id)} onClick={() => f.languages.length > 1 || !f.languages.includes(id) ? toggleIn('languages', id) : null}
                      className={`rounded-lg border px-3 py-1.5 text-sm transition ${f.languages.includes(id) ? 'border-brand-500 bg-brand-500/15 text-white' : 'border-white/10 text-slate-400 hover:text-white'}`}>{label}</button>))}</div>
                  <p className="mt-1.5 text-xs text-slate-500">The agent replies in whichever of these the customer uses.</p></div>
              </div>
            </Card>
            <Card title="Working hours & site-visit slots" desc="Appointment slots are generated from these hours.">
              <div className="space-y-2">{DAYS.map(([k, label]) => {
                const h = f.operating_hours?.[k]
                const upd = (v: any) => setF({ ...f, operating_hours: { ...f.operating_hours, [k]: v } })
                return (
                  <div key={k} className="flex items-center gap-3">
                    <Switch checked={!!h} onChange={(on) => upd(on ? ['09:00', '18:00'] : null)} label={`${label} open`} />
                    <span className="w-24 text-sm text-slate-300">{label}</span>
                    {h ? <><input type="time" aria-label={`${label} opens`} value={h[0]} onChange={(e) => upd([e.target.value, h[1]])} className="field h-8 w-28 py-0" /><span className="text-slate-500">to</span>
                      <input type="time" aria-label={`${label} closes`} value={h[1]} onChange={(e) => upd([h[0], e.target.value])} className="field h-8 w-28 py-0" /></> : <span className="text-sm text-slate-500">Closed</span>}
                  </div>)
              })}</div>
              <div className="mt-4 grid gap-4 sm:grid-cols-2">
                <Field label="Slot length"><Select value={f.slot_minutes} onChange={set('slot_minutes')}>{[30, 60, 90, 120].map((m) => <option key={m} value={m}>{m} minutes</option>)}</Select></Field>
                <label className="flex items-center gap-3 self-end pb-1.5 text-sm text-slate-300"><Switch checked={f.require_booking_approval} onChange={(v) => setF({ ...f, require_booking_approval: v })} label="Require staff approval" />Staff must approve each booking</label>
              </div>
            </Card>
            <Card title="Escalation rules" desc="When the agent hands the chat to your team.">
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Escalation keywords (comma separated)" hint="If a customer message contains one, a person is brought in immediately." className="sm:col-span-2"><Input value={f.keywords} onChange={set('keywords')} placeholder="complaint, refund, legal" /></Field>
                <Field label="Hand over after this many AI replies"><Input type="number" min={3} max={200} value={f.max_ai_turns} onChange={set('max_ai_turns')} /></Field>
                <Field label="Start a fresh conversation after (hours of silence)"><Input type="number" min={1} max={168} value={f.session_timeout_hours} onChange={set('session_timeout_hours')} /></Field>
                <Field label="Messages remembered per conversation"><Input type="number" min={4} max={60} value={f.memory_messages} onChange={set('memory_messages')} /></Field>
              </div>
              <p className="mt-3 text-xs text-slate-500">The agent also escalates whenever a customer asks for a person, or if it fails to produce an answer.</p>
            </Card>
            <Card title="Knowledge & allowed actions" desc="Switch off anything you do not want the agent to do on its own.">
              <label className="mb-3 flex items-center justify-between gap-3 rounded-xl border border-white/[0.07] px-3 py-2.5 text-sm text-slate-200">
                <span>Use the knowledge base<span className="block text-xs text-slate-500">Retrieve from documents and FAQs before answering</span></span>
                <Switch checked={f.knowledge_enabled} onChange={(v) => setF({ ...f, knowledge_enabled: v })} label="Use knowledge base" /></label>
              <ul className="space-y-1.5">{d.tools.map((t: any) => (
                <li key={t.name} className="flex items-center justify-between gap-3 rounded-xl border border-white/[0.07] px-3 py-2">
                  <span className="min-w-0"><span className="flex items-center gap-2 font-mono text-xs text-slate-200">{t.name}{!t.available_in_plan && <Badge tone="violet">needs upgrade</Badge>}</span><span className="block truncate text-xs text-slate-500" title={t.description}>{t.description}</span></span>
                  <Switch checked={f.allowed_tools.includes(t.name) && t.available_in_plan} disabled={!t.available_in_plan} onChange={() => toggleIn('allowed_tools', t.name)} label={`Allow ${t.name}`} />
                </li>))}</ul>
            </Card>
          </fieldset>
          <div className="sticky bottom-4 z-10 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-white/10 bg-ink-850/95 px-5 py-3 shadow-2xl backdrop-blur">
            <label className="flex items-center gap-3 text-sm text-slate-200"><Switch checked={f.ai_enabled} disabled={ro} onChange={(v) => setF({ ...f, ai_enabled: v })} label="AI agent enabled" />
              AI agent {f.ai_enabled ? 'answers customers automatically' : 'is switched off — your team answers everything'}</label>
            {ro ? <span className="text-xs text-slate-500">Your role can view but not change this.</span> : <Button type="submit" loading={save.isPending}>Save changes</Button>}
          </div>
        </form>
      )}</Query>
    </div>
  )
}
