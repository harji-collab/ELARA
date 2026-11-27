import { Bot, CalendarCheck, Clock, MessageSquare, MessagesSquare, Star, UserCheck, UserRoundSearch, Users } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { AXIS, GRID, Legend, SERIES, TIP } from '@/components/charts'
import { Badge, Card, Empty, PageHeader, Query, Stat, StatusBadge, useApi } from '@/components/ui'
import { useAuth } from '@/lib/auth'
import { ago, cn, hasTamil, num, pct } from '@/lib/utils'


export default function Overview() {
  const { me, tenant } = useAuth()
  const ov = useApi<any>('/api/analytics/overview', undefined, { refetchInterval: 15_000 })
  const detail = useApi<any>('/api/analytics/detail', { days: 14 })
  const convs = useApi<any[]>('/api/conversations', { limit: 6 }, { refetchInterval: 15_000 })
  return (
    <div>
      <PageHeader title={`Vanakkam, ${me?.full_name?.split(' ')[0] || 'there'}`} desc={`Here is how ${tenant?.name} is doing.`} />
      <Query q={ov}>{(d) => (
        <>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-5">
            <Stat label="Total conversations" value={num(d.total_conversations)} sub={d.simulator_conversations ? `${d.simulator_conversations} from simulator` : undefined} icon={<MessagesSquare className="h-4 w-4" />} />
            <Stat label="Active now" value={num(d.active_conversations)} sub="Open, last 24 hours" icon={<MessageSquare className="h-4 w-4" />} tone="green" />
            <Stat label="Customers" value={num(d.total_customers)} icon={<Users className="h-4 w-4" />} tone="violet" />
            <Stat label="Leads generated" value={num(d.leads_generated)} icon={<UserRoundSearch className="h-4 w-4" />} />
            <Stat label="Qualified leads" value={num(d.qualified_leads)} icon={<Star className="h-4 w-4" />} tone="amber" />
            <Stat label="Appointments booked" value={num(d.appointments_booked)} icon={<CalendarCheck className="h-4 w-4" />} tone="green" />
            <Stat label="AI resolution rate" value={pct(d.ai_resolution_rate)} sub="Answered without a human" icon={<Bot className="h-4 w-4" />} tone="violet" />
            <Stat label="Human escalation rate" value={pct(d.human_escalation_rate)} icon={<UserCheck className="h-4 w-4" />} tone="amber" />
            <Stat label="Avg. response time" value={d.avg_response_ms == null ? '—' : d.avg_response_ms < 1000 ? `${d.avg_response_ms} ms` : `${(d.avg_response_ms / 1000).toFixed(1)} s`} sub="AI replies, measured" icon={<Clock className="h-4 w-4" />} />
            <Stat label="Plan usage" value={`${d.usage.percent}%`} sub={`${d.usage.conversations_used} of ${d.usage.conversation_limit} this month`} icon={<MessagesSquare className="h-4 w-4" />} tone={d.usage.percent >= 80 ? 'amber' : 'blue'} />
          </div>
          <div className="mt-5 grid gap-5 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
            <Card title="Conversations & leads" desc="Last 14 days" action={<Legend items={[['Conversations', SERIES[0]], ['Leads', SERIES[1]]]} />}>
              <div className="h-64">
                {detail.data && <ResponsiveContainer width="100%" height="100%">
                  <AreaChart data={detail.data.daily} margin={{ left: -24, right: 8, top: 8 }}>
                    <defs>
                      <linearGradient id="gc" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor={SERIES[0]} stopOpacity={0.3} /><stop offset="1" stopColor={SERIES[0]} stopOpacity={0} /></linearGradient>
                      <linearGradient id="gl" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor={SERIES[1]} stopOpacity={0.25} /><stop offset="1" stopColor={SERIES[1]} stopOpacity={0} /></linearGradient>
                    </defs>
                    <CartesianGrid stroke={GRID} vertical={false} />
                    <XAxis dataKey="day" tickFormatter={(v) => v.slice(5)} {...AXIS} />
                    <YAxis allowDecimals={false} {...AXIS} />
                    <Tooltip {...TIP} />
                    <Area isAnimationActive={false} type="monotone" dataKey="conversations" name="Conversations" stroke={SERIES[0]} strokeWidth={2} fill="url(#gc)" />
                    <Area isAnimationActive={false} type="monotone" dataKey="leads" name="Leads" stroke={SERIES[1]} strokeWidth={2} fill="url(#gl)" />
                  </AreaChart>
                </ResponsiveContainer>}
              </div>
            </Card>
            <Card title="Recent conversations" action={<Link to="conversations" className="text-xs text-brand-300 hover:text-brand-200">View all</Link>} className="p-0 [&>div:first-child]:px-5 [&>div:first-child]:pt-5">
              {convs.data?.length === 0 && <Empty title="No conversations yet" desc="Try the simulator to see your agent in action." action={<Link to="simulator" className="text-sm font-medium text-brand-300">Open simulator →</Link>} />}
              <ul className="divide-y divide-white/[0.05]">
                {convs.data?.map((c) => (
                  <li key={c.id}><Link to={`conversations?c=${c.id}`} className="flex items-center gap-3 px-5 py-3 transition hover:bg-white/[0.03]">
                    <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-white/10 text-xs font-semibold text-white">{(c.customer_name || '#').slice(0, 1).toUpperCase()}</span>
                    <span className="min-w-0 flex-1">
                      <span className="flex items-center gap-2"><span className="truncate text-sm font-medium text-slate-100">{c.customer_name || c.customer_phone}</span>{c.channel === 'simulator' && <Badge tone="amber">simulator</Badge>}</span>
                      <span className={cn('block truncate text-xs text-slate-500', hasTamil(c.last_message || '') && 'tamil')}>{c.last_message}</span>
                    </span>
                    <span className="flex shrink-0 flex-col items-end gap-1"><span className="text-[11px] text-slate-500">{ago(c.last_message_at)}</span><StatusBadge status={c.assignee} /></span>
                  </Link></li>
                ))}
              </ul>
            </Card>
          </div>
        </>
      )}</Query>
    </div>
  )
}
