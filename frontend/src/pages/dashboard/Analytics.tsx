import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { AXIS, GRID, Legend, RankBars, SERIES, TIP } from '@/components/charts'
import { Badge, Card, Empty, PageHeader, Query, Stat, Table, Tabs, useApi } from '@/components/ui'
import { cn, hasTamil, num, pct, title } from '@/lib/utils'

const FUNNEL = ['new', 'contacted', 'qualified', 'site_visit', 'won', 'lost']

export default function Analytics() {
  const [days, setDays] = useState<'7' | '30' | '90'>('30')
  const q = useApi<any>('/api/analytics/detail', { days })
  return (
    <div>
      <PageHeader title="Analytics" desc="Measured from your own conversations, leads and bookings. Simulator chats are included.">
        <Tabs value={days} onChange={setDays} items={[{ id: '7', label: '7 days' }, { id: '30', label: '30 days' }, { id: '90', label: '90 days' }]} />
      </PageHeader>
      <Query q={q}>{(d) => {
        const res = d.resolution ?? { ai: 0, human: 0 }
        const resTotal = res.ai + res.human
        const funnel = FUNNEL.map((s) => ({ label: title(s), value: d.lead_funnel?.find((x: any) => x.status === s)?.count ?? 0 }))
        const cost = (d.usage_by_provider ?? []).reduce((a: number, r: any) => a + Number(r.cost_usd), 0)
        const anySim = (d.usage_by_provider ?? []).some((r: any) => r.simulated)
        return (
          <div className="space-y-5">
            <Card title="Daily conversations and leads" action={<Legend items={[['Conversations', SERIES[0]], ['Leads', SERIES[1]]]} />}>
              <div className="h-64"><ResponsiveContainer width="100%" height="100%">
                <LineChart data={d.daily} margin={{ left: -24, right: 8, top: 8 }}>
                  <CartesianGrid stroke={GRID} vertical={false} />
                  <XAxis dataKey="day" tickFormatter={(v) => v.slice(5)} minTickGap={24} {...AXIS} /><YAxis allowDecimals={false} {...AXIS} />
                  <Tooltip {...TIP} />
                  <Line isAnimationActive={false} type="monotone" dataKey="conversations" name="Conversations" stroke={SERIES[0]} strokeWidth={2} dot={false} activeDot={{ r: 4, stroke: '#0E1428', strokeWidth: 2 }} />
                  <Line isAnimationActive={false} type="monotone" dataKey="leads" name="Leads" stroke={SERIES[1]} strokeWidth={2} dot={false} activeDot={{ r: 4, stroke: '#0E1428', strokeWidth: 2 }} />
                </LineChart>
              </ResponsiveContainer></div>
            </Card>
            {!d.advanced ? (
              <Card><Empty title="Advanced analytics are part of the Professional plan" desc="Monthly trends, lead conversion, common questions, most requested properties and AI cost tracking." action={<Link to="/app/billing" className="text-sm font-medium text-brand-300">View plans →</Link>} /></Card>
            ) : <>
              <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                <Stat label="Conversation → lead" value={pct(d.conversion.conversation_to_lead_pct)} sub={`${num(d.conversion.from_conversations)} of ${num(d.conversion.conversations)} conversations produced a lead`} />
                <Stat label="Lead → won" value={pct(d.conversion.lead_to_won_pct)} sub={`${num(d.conversion.won)} won`} tone="green" />
                <Stat label="Resolved by AI" value={resTotal ? `${Math.round((res.ai / resTotal) * 100)}%` : '—'} sub={`${num(res.ai)} conversations`} tone="violet" />
                <Stat label="Needed a human" value={resTotal ? `${Math.round((res.human / resTotal) * 100)}%` : '—'} sub={`${num(res.human)} conversations`} tone="amber" />
              </div>
              <div className="grid gap-5 xl:grid-cols-2">
                <Card title="Monthly activity" desc="Last 6 months" action={<Legend items={[['Conversations', SERIES[0]], ['Leads', SERIES[1]], ['Appointments', SERIES[2]]]} />}>
                  <div className="h-60"><ResponsiveContainer width="100%" height="100%">
                    <BarChart data={d.monthly} margin={{ left: -24, right: 8, top: 8 }} barGap={2} barCategoryGap="28%">
                      <CartesianGrid stroke={GRID} vertical={false} /><XAxis dataKey="month" {...AXIS} /><YAxis allowDecimals={false} {...AXIS} /><Tooltip {...TIP} />
                      <Bar isAnimationActive={false} dataKey="conversations" name="Conversations" fill={SERIES[0]} radius={[4, 4, 0, 0]} maxBarSize={22} />
                      <Bar isAnimationActive={false} dataKey="leads" name="Leads" fill={SERIES[1]} radius={[4, 4, 0, 0]} maxBarSize={22} />
                      <Bar isAnimationActive={false} dataKey="appointments" name="Appointments" fill={SERIES[2]} radius={[4, 4, 0, 0]} maxBarSize={22} />
                    </BarChart>
                  </ResponsiveContainer></div>
                </Card>
                <Card title="AI resolution versus human resolution" desc="All conversations to date">
                  {resTotal === 0 ? <Empty title="No conversations yet" /> : <>
                    <div className="flex h-9 gap-0.5 overflow-hidden rounded-lg" role="img" aria-label={`AI ${res.ai}, human ${res.human}`}>
                      {res.ai > 0 && <div style={{ width: `${(res.ai / resTotal) * 100}%`, background: SERIES[0] }} title={`AI: ${res.ai}`} />}
                      {res.human > 0 && <div style={{ width: `${(res.human / resTotal) * 100}%`, background: SERIES[1] }} title={`Human: ${res.human}`} />}
                    </div>
                    <div className="mt-4 grid grid-cols-2 gap-4">
                      {[['Handled by AI alone', res.ai, SERIES[0]], ['Escalated or taken over', res.human, SERIES[1]]].map(([l, v, c]) => (
                        <div key={l as string}><p className="flex items-center gap-1.5 text-xs text-slate-400"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: c as string }} />{l}</p>
                          <p className="mt-1 text-2xl font-semibold text-white">{num(v as number)} <span className="text-sm font-normal text-slate-500">({Math.round(((v as number) / resTotal) * 100)}%)</span></p></div>))}
                    </div></>}
                </Card>
                <Card title="Lead pipeline" desc="Leads by current status"><RankBars rows={funnel} /></Card>
                <Card title="What customers ask for" desc={`Agent actions in the last ${d.days} days`}>
                  {d.topics.every((t: any) => t.count === 0) ? <Empty title="No activity in this period" /> : <RankBars rows={d.topics.map((t: any) => ({ label: t.topic, value: t.count }))} />}
                </Card>
                <Card title="Most requested properties" desc="How often customers asked for details">
                  {d.top_properties.length === 0 ? <Empty title="No property requests yet" /> : <RankBars rows={d.top_properties.map((p: any) => ({ label: p.name, sub: `${p.code} · ${p.location}`, value: p.request_count }))} />}
                </Card>
                <Card title="Common customer messages" desc="Most repeated messages, as typed">
                  {d.common_questions.length === 0 ? <Empty title="Not enough messages yet" /> : (
                    <ol className="space-y-2">{d.common_questions.map((c: any, i: number) => (
                      <li key={i} className="flex items-start justify-between gap-3 text-sm"><span className={cn('text-slate-300', hasTamil(c.question) && 'tamil')}>“{c.question}”</span><Badge>{c.count}×</Badge></li>))}</ol>)}
                </Card>
              </div>
              <Card title="AI usage and estimated cost" desc={`Last ${d.days} days · estimates from token counts and configured prices, not an invoice`}
                action={<p className="text-right"><span className="text-xl font-semibold text-white">${cost.toFixed(4)}</span><span className="block text-[11px] text-slate-500">estimated</span></p>}>
                {anySim && <p className="mb-3 text-xs text-amber-300">Some or all usage came from the simulated agent, which costs nothing. Token counts for it are approximations.</p>}
                <div className="h-44"><ResponsiveContainer width="100%" height="100%">
                  <BarChart data={d.usage_daily} margin={{ left: -8, right: 8, top: 8 }}>
                    <CartesianGrid stroke={GRID} vertical={false} /><XAxis dataKey="day" tickFormatter={(v) => v.slice(5)} minTickGap={24} {...AXIS} /><YAxis {...AXIS} tickFormatter={(v) => (v >= 1000 ? `${v / 1000}k` : v)} />
                    <Tooltip {...TIP} formatter={(v: number) => [num(v), 'Tokens']} />
                    <Bar isAnimationActive={false} dataKey="tokens" name="Tokens" fill={SERIES[0]} radius={[4, 4, 0, 0]} maxBarSize={28} />
                  </BarChart>
                </ResponsiveContainer></div>
                <Table head={['Provider', 'Model', 'Type', 'Calls', 'Input tokens', 'Output tokens', 'Est. cost (USD)']} empty={d.usage_by_provider.length === 0}>
                  {d.usage_by_provider.map((r: any, i: number) => (
                    <tr key={i}><td className="td">{r.provider} {r.simulated && <Badge tone="amber">simulated</Badge>}</td><td className="td font-mono text-xs">{r.model || '—'}</td><td className="td">{title(r.kind)}</td>
                      <td className="td tabular-nums">{num(r.calls)}</td><td className="td tabular-nums">{num(r.input_tokens)}</td><td className="td tabular-nums">{num(r.output_tokens)}</td><td className="td tabular-nums">${Number(r.cost_usd).toFixed(4)}</td></tr>))}
                </Table>
              </Card>
            </>}
          </div>
        )
      }}</Query>
    </div>
  )
}
