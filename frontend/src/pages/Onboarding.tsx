import { ArrowLeft, ArrowRight, Building2, Car, Check, GraduationCap, PartyPopper, Plane, ShoppingBag, Stethoscope } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { Logo } from '@/components/Logo'
import { ProfileForm } from '@/components/ProfileForm'
import { Badge, Button, Card, Field, Input, Loading, useAct, useApi } from '@/components/ui'
import { api } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { useTenant } from '@/lib/tenant'
import { cn } from '@/lib/utils'
import AgentConfig from './dashboard/AgentConfig'
import Integrations from './dashboard/Integrations'
import Knowledge from './dashboard/Knowledge'
import Simulator from './dashboard/Simulator'

const STEPS = ['Register business', 'Select industry', 'Business details', 'Upload documents', 'AI personality', 'Connect WhatsApp', 'Test the agent', 'Activate']
const INDUSTRIES = [
  { id: 'real_estate', name: 'Real estate', icon: Building2, ready: true, text: 'Property search, lead qualification and site-visit booking.' },
  { id: 'automobile', name: 'Automobile', icon: Car, ready: false }, { id: 'travel', name: 'Travel', icon: Plane, ready: false },
  { id: 'education', name: 'Education', icon: GraduationCap, ready: false }, { id: 'clinic', name: 'Clinic', icon: Stethoscope, ready: false }, { id: 'retail', name: 'Retail', icon: ShoppingBag, ready: false },
]

export default function Onboarding() {
  const { me, tenant, refresh, selectTenant, logout } = useAuth()
  const [params] = useSearchParams()
  const creating = params.get('new') === '1' || !tenant
  const nav = useNavigate()
  const [name, setName] = useState('')
  const create = useAct(() => api('/api/tenants', { body: { name, industry: 'real_estate' }, tenant: null }), { onDone: async (t) => { await refresh(); selectTenant(t.id); nav('/onboarding', { replace: true }) } })
  return (
    <div className="min-h-screen">
      <header className="flex h-16 items-center justify-between border-b border-white/[0.07] px-5">
        <Logo />
        <div className="flex items-center gap-3 text-sm text-slate-400"><span className="hidden sm:inline">{me?.email}</span>
          {tenant && <Link to="/app" className="text-brand-300 hover:text-brand-200">Skip to dashboard</Link>}<button onClick={logout} className="hover:text-white">Log out</button></div>
      </header>
      {creating ? (
        <div className="mx-auto max-w-lg px-5 py-14">
          <Stepper step={1} />
          <Card className="mt-8">
            <h1 className="text-xl font-semibold text-white">Register your business</h1>
            <p className="mt-1 text-sm text-slate-400">This creates a private workspace. Your data is never visible to other businesses.</p>
            <form onSubmit={(e) => { e.preventDefault(); create.mutate(undefined) }} className="mt-6 space-y-4">
              <Field label="Business name"><Input required minLength={2} maxLength={120} autoFocus value={name} onChange={(e) => setName(e.target.value)} placeholder="Chennai Homes Realty" /></Field>
              <Button type="submit" size="lg" className="w-full" loading={create.isPending}>Create workspace <ArrowRight className="h-4 w-4" /></Button>
            </form>
          </Card>
        </div>
      ) : <Wizard />}
    </div>
  )
}

function Stepper({ step, onGo, max = 1 }: { step: number; onGo?: (n: number) => void; max?: number }) {
  return (
    <ol className="flex items-center gap-1 overflow-x-auto pb-1" aria-label="Setup progress">
      {STEPS.map((s, i) => {
        const n = i + 1, done = n < step, current = n === step
        return (
          <li key={s} className="flex flex-1 items-center gap-1">
            <button disabled={!onGo || n > max} onClick={() => onGo?.(n)} aria-current={current ? 'step' : undefined} title={s}
              className={cn('flex h-8 shrink-0 items-center gap-2 rounded-full px-2.5 text-xs font-medium transition', current ? 'bg-gradient-to-r from-brand-500 to-violet-500 text-white' : done ? 'bg-emerald-500/15 text-emerald-300' : 'bg-white/5 text-slate-500', onGo && n <= max && 'hover:brightness-125')}>
              {done ? <Check className="h-3.5 w-3.5" /> : <span>{n}</span>}{current && <span className="whitespace-nowrap">{s}</span>}
            </button>
            {n < STEPS.length && <span className={cn('h-px min-w-2 flex-1', done ? 'bg-emerald-500/40' : 'bg-white/10')} />}
          </li>)
      })}
    </ol>
  )
}

function Wizard() {
  const { info, isLoading, can } = useTenant()
  const { refresh } = useAuth()
  const nav = useNavigate()
  const [step, setStep] = useState(0)
  useEffect(() => { if (info && step === 0) setStep(Math.max(2, Math.min(8, info.tenant.onboarding_step))) }, [info, step])
  const persist = useAct((n: number) => api('/api/tenant', { method: 'PATCH', body: { onboarding_step: n } }), { invalidate: ['/api/tenant'] })
  const setIndustry = useAct((industry: string) => api('/api/tenant', { method: 'PATCH', body: { industry } }), { invalidate: ['/api/tenant'] })
  const activate = useAct(() => api('/api/tenant/activate', { method: 'POST' }), { invalidate: ['/api/tenant'], success: 'Your agent is live!', onDone: async () => { await refresh(); nav('/app') } })
  const status = useApi<any>(step >= 6 ? '/api/integrations/status' : null)
  const kb = useApi<any>(step === 8 ? '/api/kb/documents' : null)
  const props = useApi<any[]>(step === 8 ? '/api/properties' : null)
  if (isLoading || !info || step === 0) return <Loading />
  if (info.tenant.status !== 'onboarding') return <div className="mx-auto max-w-lg px-5 py-16 text-center"><PartyPopper className="mx-auto h-8 w-8 text-emerald-400" /><h1 className="mt-4 text-xl font-semibold text-white">Setup is complete</h1><Link to="/app" className="mt-6 inline-block"><Button>Open dashboard</Button></Link></div>
  if (!can('manage_agent')) return <div className="mx-auto max-w-lg px-5 py-16 text-center text-sm text-slate-400">Setup is being completed by the business owner. <Link className="text-brand-300" to="/app">Open dashboard</Link></div>
  const max = Math.max(step, info.tenant.onboarding_step)
  const go = (n: number) => { setStep(n); if (n > info.tenant.onboarding_step) persist.mutate(n); window.scrollTo({ top: 0 }) }
  const connected = status.data?.whatsapp.accounts.some((a: any) => a.status === 'connected')
  const wide = step === 4 || step === 5 || step === 6 || step === 7
  return (
    <div className={cn('mx-auto px-5 py-8', wide ? 'max-w-6xl' : 'max-w-3xl')}>
      <Stepper step={step} onGo={go} max={max} />
      <div className="mt-8">
        <h1 className="text-xl font-semibold text-white">{STEPS[step - 1]}</h1>
        {step === 2 && <>
          <p className="mt-1 text-sm text-slate-400">The industry template decides which tools your agent gets.</p>
          <div className="mt-6 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">{INDUSTRIES.map((i) => (
            <button key={i.id} disabled={!i.ready} onClick={() => setIndustry.mutate(i.id)} aria-pressed={info.tenant.industry === i.id}
              className={cn('card p-5 text-left transition', i.ready ? 'hover:border-brand-500/40' : 'cursor-not-allowed opacity-50', info.tenant.industry === i.id && i.ready && 'border-brand-500 shadow-glow')}>
              <div className="flex items-center justify-between"><i.icon className="h-6 w-6 text-brand-400" />{i.ready ? info.tenant.industry === i.id && <Badge tone="blue">Selected</Badge> : <Badge>Coming soon</Badge>}</div>
              <p className="mt-3 text-sm font-semibold text-white">{i.name}</p><p className="mt-1 text-xs text-slate-400">{i.text ?? 'Template in development.'}</p>
            </button>))}</div></>}
        {step === 3 && <><p className="mt-1 text-sm text-slate-400">Customers ask for these all the time. The agent answers from exactly what you enter here.</p><Card className="mt-6"><ProfileForm submitLabel="Save and continue" onSaved={() => go(4)} /></Card></>}
        {step === 4 && <><p className="mb-6 mt-1 text-sm text-slate-400">Upload brochures and policies, and add common questions. You can also add your property listings later from the dashboard.</p><Knowledge embedded /></>}
        {step === 5 && <><p className="mb-6 mt-1 text-sm text-slate-400">Give your agent a name and a voice. Save before continuing.</p><AgentConfig embedded /></>}
        {step === 6 && <><p className="mb-6 mt-1 text-sm text-slate-400">Connect your own WhatsApp Business number. You can skip this for now and keep testing in the simulator.</p><Integrations embedded /></>}
        {step === 7 && <><p className="mb-6 mt-1 text-sm text-slate-400">Chat with your agent exactly as a customer would.</p><Simulator embedded /></>}
        {step === 8 && (
          <Card className="mt-6">
            <p className="text-sm text-slate-300">Review before going live:</p>
            <ul className="mt-4 space-y-3">
              <CheckRow ok label="Business profile" detail={info.tenant.profile?.address ? 'Address and contact details saved' : 'No address yet — the agent will say it does not have it'} warn={!info.tenant.profile?.address} />
              <CheckRow ok label="Property listings" detail={props.data ? `${props.data.filter((p) => p.available).length} available listing(s)` : '…'} warn={props.data?.filter((p) => p.available).length === 0} />
              <CheckRow ok label="Knowledge base" detail={kb.data ? `${kb.data.documents.filter((d: any) => d.status === 'indexed').length} indexed item(s)` : '…'} />
              <CheckRow ok label="AI model" detail={info.llm.simulated ? 'Simulated mode — no LLM key on the server. Real customers would get the limited rule-based agent.' : `Live model via ${info.llm.provider}`} warn={info.llm.simulated} />
              <CheckRow ok label="WhatsApp" detail={connected ? 'Number verified with Meta' : 'Not connected — the agent will only work in the simulator until you connect a number'} warn={!connected} />
            </ul>
            <p className="mt-5 text-xs text-slate-500">Activating lets the agent answer real WhatsApp customers as soon as a number is connected. You can switch it off any time in AI configuration.</p>
            <Button size="lg" className="mt-5" loading={activate.isPending} disabled={!can('manage_integrations')} onClick={() => activate.mutate(undefined)}>Activate agent</Button>
          </Card>)}
      </div>
      <div className="mt-8 flex items-center justify-between">
        <Button variant="ghost" disabled={step <= 2} onClick={() => go(step - 1)}><ArrowLeft className="h-4 w-4" />Back</Button>
        {step < 8 && step !== 3 && <Button onClick={() => go(step + 1)}>{step === 6 && !connected ? 'Skip for now' : 'Continue'} <ArrowRight className="h-4 w-4" /></Button>}
        {step === 3 && <Button variant="secondary" onClick={() => go(4)}>Skip</Button>}
      </div>
    </div>
  )
}

function CheckRow({ label, detail, warn }: { ok: boolean; label: string; detail: string; warn?: boolean }) {
  return <li className="flex items-start gap-3"><span className={cn('mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[11px] font-bold', warn ? 'bg-amber-500/20 text-amber-300' : 'bg-emerald-500/20 text-emerald-300')}>{warn ? '!' : '✓'}</span>
    <span><span className="block text-sm font-medium text-white">{label}</span><span className="block text-xs text-slate-400">{detail}</span></span></li>
}
