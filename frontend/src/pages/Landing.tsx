import { useQuery } from '@tanstack/react-query'
import { ArrowRight, BarChart3, BookOpen, Building2, CalendarCheck, Car, Check, ChevronDown, GraduationCap, Languages, MessageCircle, Plane, ShieldCheck, ShoppingBag, Stethoscope, UserCheck, Users } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ChatPhone, type ChatMsg } from '@/components/ChatPhone'
import { Logo } from '@/components/Logo'
import { Badge, Button } from '@/components/ui'
import { api } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { cn, num } from '@/lib/utils'

const SCRIPT: Omit<ChatMsg, 'id'>[] = [
  { direction: 'in', body: 'Anna, Chennai la 50 lakhs budget ku 2BHK irukka?' },
  { direction: 'out', body: 'Unga requirement ku 3 property available ah irukku:\n1. *Sunrise Enclave* — Tambaram · 2 BHK · ₹36 L\n2. *Green Meadows* — Medavakkam · 2 BHK · ₹42.5 L\n3. *Lakeview Residency* — Velachery · 2 BHK · ₹48 L\n\nFull details ku number reply pannunga.' },
  { direction: 'in', body: '3. Naalaiku site visit book panna mudiyuma?' },
  { direction: 'out', body: 'Sat, 28 Nov ku available slots:\n• 10:00 AM\n• 11:00 AM\n• 4:00 PM\nEndha time ungalukku okay?' },
  { direction: 'in', body: '11 am' },
  { direction: 'out', body: '✅ Site visit confirm aagiduchu\n📅 Sat, 28 Nov, 11:00 AM\n🏠 Lakeview Residency' },
]

const FEATURES = [
  { icon: Languages, title: 'Tamil, Tanglish & English', text: 'Detects how each customer writes and replies in the same language and style — including mixed Tamil-English.' },
  { icon: ShieldCheck, title: 'Answers from your data only', text: 'Listings, prices and policies come from your database and documents. When it doesn\'t know, it says so and offers a person.' },
  { icon: CalendarCheck, title: 'Books real appointments', text: 'Checks your actual free slots, asks the customer to confirm, then books and sends the confirmation.' },
  { icon: UserCheck, title: 'Qualifies every lead', text: 'Captures name, budget, location and requirement, scores the lead and alerts your sales team.' },
  { icon: Users, title: 'Human takeover in one click', text: 'Staff can step into any chat, pause the AI for a customer and hand back when done.' },
  { icon: BarChart3, title: 'Analytics & usage tracking', text: 'Conversations, conversions, common questions and AI usage with estimated cost — per business.' },
  { icon: BookOpen, title: 'Knowledge base', text: 'Upload PDFs, Word files and FAQs. The agent retrieves the relevant passage before it answers.' },
  { icon: MessageCircle, title: 'Official WhatsApp Cloud API', text: 'Connect your own WhatsApp Business number. Templates, 24-hour window and opt-outs are respected.' },
]
const INDUSTRIES = [
  { icon: Building2, name: 'Real estate', note: 'Full template available' }, { icon: Car, name: 'Automobile dealers', note: 'Coming next' },
  { icon: Plane, name: 'Travel agencies', note: 'Coming next' }, { icon: GraduationCap, name: 'Education', note: 'Coming next' },
  { icon: Stethoscope, name: 'Clinics', note: 'Coming next' }, { icon: ShoppingBag, name: 'Retail', note: 'Coming next' },
]
const STEPS = [
  ['Register your business', 'Create an account and tell us about your business in a few minutes.'],
  ['Add your information', 'Enter listings, upload brochures and FAQs. No technical knowledge needed.'],
  ['Connect WhatsApp', 'Link your WhatsApp Business number with the official Cloud API.'],
  ['Test and go live', 'Chat with your agent in the simulator, then activate it for customers.'],
]
const FAQ = [
  ['Does it really understand Tanglish?', 'Yes. The agent detects Tamil script, Tanglish (Tamil typed in English letters) and English per message, and answers the same way. With a Gemini API key it uses a full language model; without one, a limited rule-based simulator is used for testing.'],
  ['Can the AI make up a property or a price?', 'It is built not to. Property answers come only from records in your database that are marked available, and bookings are created by the system — not typed by the AI. If nothing matches, the customer is told so.'],
  ['Do I need my own WhatsApp Business account?', 'Yes. Each business connects its own number through Meta\'s official WhatsApp Cloud API. We never use unofficial automation.'],
  ['Is usage unlimited?', 'No. Each plan includes a monthly number of AI conversations because AI and WhatsApp costs depend on usage. You can see your usage at any time and upgrade when you need more.'],
  ['Is my customer data shared with other businesses?', 'No. Every business has an isolated workspace enforced at the database level. Platform staff cannot read your conversations unless you approve a time-limited support request.'],
  ['Can my staff take over a chat?', 'Yes. Anyone on your team can take over a conversation, reply manually, and hand it back to the AI.'],
]
const PLAN_POINTS: Record<string, string[]> = {
  starter: ['1 WhatsApp number', 'AI agent with property search', 'FAQs', 'Basic analytics'],
  professional: ['Everything in Starter', 'Document knowledge base', 'Lead management', 'Appointment scheduling', 'Advanced analytics'],
  business: ['Everything in Professional', 'Up to 3 WhatsApp numbers', 'Larger team', 'Custom configuration', 'Priority support'],
}

function Demo() {
  const [n, setN] = useState(1)
  useEffect(() => {
    const t = setTimeout(() => setN((x) => (x >= SCRIPT.length ? 1 : x + 1)), n >= SCRIPT.length ? 5000 : 1900)
    return () => clearTimeout(t)
  }, [n])
  return <ChatPhone title="Priya · Chennai Homes" subtitle="Example conversation" messages={SCRIPT.slice(0, n).map((m, i) => ({ ...m, id: String(i), status: 'read' }))} className="h-[min(540px,70svh)] min-h-[380px]" hideScrollbar />
}

export default function Landing() {
  const { me } = useAuth()
  const plans = useQuery({ queryKey: ['public-plans'], queryFn: () => api<any[]>('/api/public/plans', { tenant: null }), retry: false })
  const [open, setOpen] = useState<number | null>(0)
  const cta = me ? '/app' : '/register'
  return (
    <div className="relative overflow-x-clip">
      <div className="pointer-events-none absolute inset-x-0 top-0 h-[720px] bg-grid" />
      <div className="pointer-events-none absolute -top-40 left-1/2 h-[520px] w-[820px] -translate-x-1/2 rounded-full bg-brand-500/20 blur-[140px]" />
      <div className="pointer-events-none absolute right-0 top-64 h-[360px] w-[420px] rounded-full bg-violet-600/15 blur-[120px]" />

      <header className="sticky top-0 z-40 border-b border-white/[0.06] bg-ink-950/70 backdrop-blur-xl">
        <div className="mx-auto flex h-16 w-full max-w-[1800px] items-center justify-between px-5 sm:px-6 lg:px-10 xl:px-12">
          <Logo />
          <nav className="hidden items-center gap-7 text-sm text-slate-400 md:flex">
            {['Features', 'Industries', 'How it works', 'Pricing', 'FAQ'].map((s) => <a key={s} href={`#${s.toLowerCase().replace(/ /g, '-')}`} className="transition hover:text-white">{s}</a>)}
          </nav>
          <div className="flex items-center gap-2">
            {me ? <Link to="/app"><Button size="sm">Open dashboard</Button></Link> : <>
              <Link to="/login" className="hidden sm:block"><Button variant="ghost" size="sm">Log in</Button></Link>
              <Link to="/register"><Button size="sm">Start free trial</Button></Link></>}
          </div>
        </div>
      </header>

      <main className="relative">
        <section className="mx-auto grid w-full max-w-[1800px] items-center gap-12 px-5 pb-8 pt-16 sm:px-6 lg:grid-cols-[1.05fr_.95fr] lg:gap-12 lg:px-10 lg:pt-8 xl:grid-cols-[1.25fr_.75fr] xl:gap-16 xl:px-12">
          <div className="min-w-0 animate-fade-up">
            <Badge tone="blue" className="mb-5 px-3 py-1"><span className="h-1.5 w-1.5 rounded-full bg-brand-400" /> Built for businesses in Tamil Nadu</Badge>
            <h1 className="text-4xl font-semibold leading-[1.08] tracking-tight text-white sm:text-5xl xl:text-[44px]">
              Your WhatsApp customers, answered in <span className="gradient-text">Tamil, Tanglish and English</span>
            </h1>
            <p className="mt-5 max-w-xl text-lg leading-relaxed text-slate-400">
              An AI agent that knows your listings, qualifies leads and books site visits — using only the information you give it. Your team steps in whenever needed.
            </p>
            <p className="tamil mt-3 text-sm text-slate-500" lang="ta">உங்கள் வாடிக்கையாளர்களுக்கு, அவர்கள் மொழியிலேயே உடனடி பதில்.</p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link to={cta}><Button size="lg">Start 14-day free trial <ArrowRight className="h-4 w-4" /></Button></Link>
              <a href="#how-it-works"><Button size="lg" variant="secondary">See how it works</Button></a>
            </div>
            <ul className="mt-8 flex flex-wrap gap-x-6 gap-y-2 text-sm text-slate-400">
              {['Official WhatsApp Cloud API', 'Isolated data per business', 'No card needed for trial'].map((t) => <li key={t} className="flex items-center gap-1.5"><Check className="h-4 w-4 text-emerald-400" />{t}</li>)}
            </ul>
          </div>
          <div id="demo" className="pointer-events-none flex min-w-0 justify-center lg:justify-end"><Demo /></div>
        </section>

        <section id="features" className="mx-auto w-full max-w-[1800px] scroll-mt-20 px-5 py-20 lg:px-10 xl:px-12">
          <SectionTitle eyebrow="Features" title="Everything a front desk does — on WhatsApp, all day" />
          <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {FEATURES.map((f) => (
              <div key={f.title} className="card group p-5 transition hover:-translate-y-0.5 hover:border-brand-500/30 hover:shadow-glow">
                <span className="inline-flex rounded-xl bg-gradient-to-br from-brand-500/20 to-violet-500/20 p-2.5 text-brand-300"><f.icon className="h-5 w-5" /></span>
                <h3 className="mt-4 text-sm font-semibold text-white">{f.title}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-slate-400">{f.text}</p>
              </div>
            ))}
          </div>
        </section>

        <section id="industries" className="mx-auto w-full max-w-[1800px] scroll-mt-20 px-5 py-20 lg:px-10 xl:px-12">
          <SectionTitle eyebrow="Industries" title="Starting with real estate, expanding across Tamil Nadu" />
          <div className="mt-10 grid grid-cols-2 gap-4 md:grid-cols-3 lg:grid-cols-6">
            {INDUSTRIES.map((i, idx) => (
              <div key={i.name} className={cn('card p-5 text-center', idx === 0 && 'border-brand-500/40 shadow-glow')}>
                <i.icon className={cn('mx-auto h-6 w-6', idx === 0 ? 'text-brand-400' : 'text-slate-500')} />
                <p className="mt-3 text-sm font-medium text-white">{i.name}</p>
                <p className={cn('mt-1 text-xs', idx === 0 ? 'text-brand-300' : 'text-slate-500')}>{i.note}</p>
              </div>
            ))}
          </div>
        </section>

        <section id="how-it-works" className="mx-auto w-full max-w-[1800px] scroll-mt-20 px-5 py-20 lg:px-10 xl:px-12">
          <SectionTitle eyebrow="How it works" title="Live in an afternoon, no developer required" />
          <ol className="mt-10 grid gap-4 md:grid-cols-4">
            {STEPS.map(([t, d], i) => (
              <li key={t} className="card relative p-5">
                <span className="flex h-8 w-8 items-center justify-center rounded-full bg-gradient-to-br from-brand-500 to-violet-500 text-sm font-semibold text-white">{i + 1}</span>
                <h3 className="mt-4 text-sm font-semibold text-white">{t}</h3>
                <p className="mt-1.5 text-sm text-slate-400">{d}</p>
              </li>
            ))}
          </ol>
        </section>

        <section id="pricing" className="mx-auto w-full max-w-[1800px] scroll-mt-20 px-5 py-20 lg:px-10 xl:px-12">
          <SectionTitle eyebrow="Pricing" title="Simple plans with clear monthly limits" sub="Each plan includes a set number of AI conversations per month. Prices exclude GST." />
          <div className="mt-10 grid gap-5 lg:grid-cols-3">
            {(plans.data ?? []).map((p) => (
              <div key={p.id} className={cn('card relative flex flex-col p-6', p.id === 'professional' && 'border-brand-500/50 shadow-glow')}>
                {p.id === 'professional' && <Badge tone="blue" className="absolute -top-2.5 left-6 bg-ink-900">Most popular</Badge>}
                <h3 className="text-base font-semibold text-white">{p.name}</h3>
                <p className="mt-3"><span className="text-4xl font-semibold tracking-tight text-white">₹{num(p.price_inr)}</span><span className="text-sm text-slate-400"> / month</span></p>
                <p className="mt-1 text-sm text-slate-400">{num(p.monthly_conversation_limit)} AI conversations / month · {p.max_staff} team members</p>
                <ul className="mt-5 flex-1 space-y-2.5 text-sm text-slate-300">
                  {(PLAN_POINTS[p.id] ?? []).map((x) => <li key={x} className="flex gap-2"><Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />{x}</li>)}
                </ul>
                <Link to={cta} className="mt-6"><Button className="w-full" variant={p.id === 'professional' ? 'primary' : 'secondary'}>Start free trial</Button></Link>
              </div>
            ))}
            {plans.isError && <p className="card col-span-full p-6 text-center text-sm text-slate-400">Pricing could not be loaded right now. Please try again shortly.</p>}
          </div>
        </section>

        <section id="faq" className="mx-auto max-w-3xl scroll-mt-20 px-5 py-20">
          <SectionTitle eyebrow="FAQ" title="Questions owners ask us" />
          <div className="mt-8 space-y-2">
            {FAQ.map(([q, a], i) => (
              <div key={q} className="card overflow-hidden">
                <button onClick={() => setOpen(open === i ? null : i)} aria-expanded={open === i} className="flex w-full items-center justify-between gap-4 px-5 py-4 text-left text-sm font-medium text-white">
                  {q}<ChevronDown className={cn('h-4 w-4 shrink-0 text-slate-400 transition', open === i && 'rotate-180')} />
                </button>
                {open === i && <p className="px-5 pb-5 text-sm leading-relaxed text-slate-400">{a}</p>}
              </div>
            ))}
          </div>
        </section>

        <section className="mx-auto w-full max-w-[1800px] px-5 pb-24 lg:px-10 xl:px-12">
          <div className="relative overflow-hidden rounded-3xl border border-brand-500/30 bg-gradient-to-br from-brand-600/25 via-ink-850 to-violet-600/25 px-6 py-14 text-center">
            <h2 className="text-3xl font-semibold tracking-tight text-white">Give every enquiry an instant, accurate reply</h2>
            <p className="mx-auto mt-3 max-w-xl text-slate-300">Set up your agent, test it in the built-in WhatsApp simulator, and go live when you are ready.</p>
            <div className="mt-7 flex flex-wrap justify-center gap-3">
              <Link to={cta}><Button size="lg">Create your business account <ArrowRight className="h-4 w-4" /></Button></Link>
              {!me && <Link to="/login"><Button size="lg" variant="secondary">Log in</Button></Link>}
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-white/[0.06]">
        <div className="mx-auto flex w-full max-w-[1800px] flex-col items-center justify-between gap-4 px-5 py-8 text-sm text-slate-500 sm:flex-row lg:px-10 xl:px-12">
          <Logo /><p>© {new Date().getFullYear()} ELARA Agent · Made in Tamil Nadu</p>
        </div>
      </footer>
    </div>
  )
}

function SectionTitle({ eyebrow, title, sub }: { eyebrow: string; title: string; sub?: string }) {
  return (
    <div className="mx-auto max-w-2xl text-center">
      <p className="text-xs font-semibold uppercase tracking-[0.2em] text-brand-400">{eyebrow}</p>
      <h2 className="mt-3 text-3xl font-semibold tracking-tight text-white">{title}</h2>
      {sub && <p className="mt-3 text-sm text-slate-400">{sub}</p>}
    </div>
  )
}
