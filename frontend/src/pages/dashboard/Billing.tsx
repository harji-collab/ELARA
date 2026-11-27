import { Check } from 'lucide-react'
import { Badge, Button, Card, PageHeader, Query, Stat, useAct, useApi, useToast } from '@/components/ui'
import { api } from '@/lib/api'
import { useTenant } from '@/lib/tenant'
import { cn, day, num } from '@/lib/utils'

const FEATURE_LABEL: Record<string, string> = { knowledge_base: 'Document knowledge base', leads: 'Lead management', appointments: 'Appointment scheduling', advanced_analytics: 'Advanced analytics', custom_config: 'Custom configuration', priority_support: 'Priority support' }

export default function Billing() {
  const { can } = useTenant()
  const toast = useToast()
  const q = useApi<any>('/api/billing')
  const sub = useAct((plan_id: string) => api('/api/billing/subscribe', { body: { plan_id } }), { invalidate: ['/api/billing'], onDone: (r) => { if (r.checkout_url) window.open(r.checkout_url, '_blank', 'noopener'); else toast('Subscription created. Complete payment from the Razorpay email.') } })
  return (
    <div>
      <PageHeader title="Plan & usage" desc="Plans include a fixed number of AI conversations per month. There is no unlimited plan because AI and WhatsApp costs depend on usage." />
      <Query q={q}>{(d) => {
        const u = d.usage
        return (
          <div className="space-y-5">
            <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
              <Stat label="Current plan" value={u.plan.name} sub={d.subscription_status === 'trialing' ? `Free trial until ${day(d.trial_ends_at)}` : `Subscription ${d.subscription_status.replace(/_/g, ' ')}`} />
              <Stat label="Conversations this month" value={`${num(u.conversations_used)} / ${num(u.conversation_limit)}`} sub="WhatsApp only. Simulator chats are free." tone={u.limit_reached ? 'amber' : 'green'} />
              <Stat label="Team members" value={`${u.staff_count} / ${u.plan.max_staff}`} tone="violet" />
              <Stat label="Est. AI cost this month" value={`$${u.estimated_ai_cost_usd.toFixed(4)}`} sub={u.includes_simulated_usage ? 'Includes simulated usage (free)' : `${num(u.llm_calls)} model calls`} />
            </div>
            <Card>
              <div className="flex items-center justify-between text-sm"><span className="text-slate-300">Monthly conversation allowance</span><span className="font-medium text-white">{u.percent}% used</span></div>
              <div className="mt-2 h-2.5 overflow-hidden rounded-full bg-white/10"><div className={cn('h-full rounded-full', u.percent >= 100 ? 'bg-rose-500' : u.percent >= 80 ? 'bg-amber-400' : 'bg-gradient-to-r from-brand-500 to-violet-500')} style={{ width: `${Math.min(100, u.percent)}%` }} /></div>
              <p className="mt-2 text-xs text-slate-500">When the allowance is used up, new conversations are routed to your team instead of the AI. Conversations already in progress continue. The counter resets on the 1st of each month.</p>
            </Card>
            <div className="grid gap-5 lg:grid-cols-3">
              {d.plans.map((p: any) => {
                const current = p.id === u.plan.id
                return (
                  <div key={p.id} className={cn('card flex flex-col p-6', current && 'border-brand-500/50 shadow-glow')}>
                    <div className="flex items-center justify-between"><h3 className="text-base font-semibold text-white">{p.name}</h3>{current && <Badge tone="blue">Current plan</Badge>}</div>
                    <p className="mt-3"><span className="text-3xl font-semibold text-white">₹{num(p.price_inr)}</span><span className="text-sm text-slate-400"> / month + GST</span></p>
                    <ul className="mt-5 flex-1 space-y-2 text-sm text-slate-300">
                      {[`${num(p.monthly_conversation_limit)} AI conversations / month`, `${p.max_whatsapp_numbers} WhatsApp number${p.max_whatsapp_numbers > 1 ? 's' : ''}`, `${p.max_staff} team members`, 'FAQs and property search',
                        ...(p.max_documents ? [`${p.max_documents} knowledge documents`] : []), ...Object.entries(p.features).filter(([k, v]) => v && k !== 'knowledge_base').map(([k]) => FEATURE_LABEL[k] ?? k)]
                        .map((x) => <li key={x} className="flex gap-2"><Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />{x}</li>)}
                    </ul>
                    {can('manage_billing') && (!current || d.subscription_status !== 'active') && (
                      <Button className="mt-6" variant={current ? 'primary' : 'secondary'} disabled={!d.payments.razorpay_configured} loading={sub.isPending && sub.variables === p.id} onClick={() => sub.mutate(p.id)}>
                        {current ? 'Subscribe to this plan' : `Switch to ${p.name}`}</Button>)}
                  </div>)
              })}
            </div>
            {!d.payments.razorpay_configured && <p className="rounded-xl border border-white/[0.07] bg-white/[0.02] px-4 py-3 text-sm text-slate-400">Online payment (Razorpay) is not configured on this platform yet, so plan changes are made by the platform team. The buttons above are disabled until payments are set up.</p>}
            {!can('manage_billing') && <p className="text-xs text-slate-500">Only the business owner can change the plan.</p>}
          </div>
        )
      }}</Query>
    </div>
  )
}
