import { ArrowLeft, Bot, CheckCheck, Hand, Pause, Play, Search, Send, Trash2, UserRound, Wrench } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { waText } from '@/components/ChatPhone'
import { Badge, Button, Empty, Input, Loading, Modal, Select, StatusBadge, Tabs, useAct, useApi } from '@/components/ui'
import { api } from '@/lib/api'
import { useTenant } from '@/lib/tenant'
import { ago, cn, hasTamil, inr, time, when } from '@/lib/utils'

const LANG: Record<string, string> = { ta: 'Tamil', tanglish: 'Tanglish', en: 'English' }

export default function Conversations() {
  const [params, setParams] = useSearchParams()
  const selected = params.get('c')
  const [filter, setFilter] = useState<'all' | 'ai' | 'human' | 'closed'>('all')
  const [q, setQ] = useState('')
  const [search, setSearch] = useState('')
  useEffect(() => { const t = setTimeout(() => setSearch(q), 300); return () => clearTimeout(t) }, [q])
  const list = useApi<any[]>('/api/conversations', { q: search, assignee: filter === 'ai' || filter === 'human' ? filter : 'all', status: filter === 'closed' ? 'closed' : filter === 'all' ? 'all' : 'open' }, { refetchInterval: 5000 })
  return (
    <div className="card flex h-[calc(100dvh-var(--chrome))] min-h-[520px] overflow-hidden">
      <div className={cn('flex w-full flex-col border-r border-white/[0.07] md:w-[340px] md:shrink-0', selected && 'hidden md:flex')}>
        <div className="space-y-3 border-b border-white/[0.07] p-3">
          <div className="relative"><Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" /><Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search name, phone or message" className="pl-9" aria-label="Search conversations" /></div>
          <Tabs value={filter} onChange={setFilter} items={[{ id: 'all', label: 'All' }, { id: 'ai', label: 'AI' }, { id: 'human', label: 'Needs human' }, { id: 'closed', label: 'Closed' }]} />
        </div>
        <div className="flex-1 overflow-y-auto">
          {list.isLoading && <Loading />}
          {list.data?.length === 0 && <Empty title="No conversations" desc={search ? 'Nothing matches your search.' : 'Customer chats will appear here as they arrive.'} />}
          {list.data?.map((c) => (
            <button key={c.id} onClick={() => setParams({ c: c.id })} className={cn('flex w-full items-start gap-3 border-b border-white/[0.05] px-3 py-3 text-left transition hover:bg-white/[0.04]', selected === c.id && 'bg-brand-500/10')}>
              <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-white/10 text-xs font-semibold text-white">{(c.customer_name || '#').slice(0, 1).toUpperCase()}</span>
              <span className="min-w-0 flex-1">
                <span className="flex items-center justify-between gap-2"><span className="truncate text-sm font-medium text-slate-100">{c.customer_name || c.customer_phone}</span><span className="shrink-0 text-[11px] text-slate-500">{ago(c.last_message_at)}</span></span>
                <span className={cn('mt-0.5 block truncate text-xs text-slate-400', hasTamil(c.last_message || '') && 'tamil')}>{c.last_message}</span>
                <span className="mt-1.5 flex flex-wrap gap-1">
                  {c.status === 'closed' ? <Badge>closed</Badge> : c.assignee === 'human' ? <Badge tone="amber"><UserRound className="h-3 w-3" />human</Badge> : <Badge tone="violet"><Bot className="h-3 w-3" />AI</Badge>}
                  {c.ai_paused && <Badge tone="amber">AI paused</Badge>}{c.escalated && <Badge tone="red">escalated</Badge>}{c.channel === 'simulator' && <Badge>simulator</Badge>}
                </span>
              </span>
            </button>
          ))}
        </div>
      </div>
      <div className={cn('min-w-0 flex-1', !selected && 'hidden md:block')}>
        {selected ? <Thread id={selected} onBack={() => setParams({})} /> : <div className="flex h-full items-center justify-center"><Empty title="Select a conversation" desc="Read the full history, take over from the AI or reply as your team." /></div>}
      </div>
    </div>
  )
}

function Thread({ id, onBack }: { id: string; onBack: () => void }) {
  const { can } = useTenant()
  const q = useApi<any>(`/api/conversations/${id}`, undefined, { refetchInterval: 4000 })
  const [text, setText] = useState('')
  const [tpl, setTpl] = useState(false)
  const [panel, setPanel] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const end = useRef<HTMLDivElement>(null)
  const count = q.data?.messages.length
  useEffect(() => { end.current?.scrollIntoView({ block: 'nearest' }) }, [count, id])
  const inv = { invalidate: ['/api/conversations', '/api/tenant'] }
  const send = useAct((body: string) => api(`/api/conversations/${id}/messages`, { body: { body } }), { ...inv, onDone: () => setText('') })
  const act = useAct((action: string) => api(`/api/conversations/${id}/action`, { body: { action } }), inv)
  const del = useAct(() => api(`/api/customers/${q.data.customer.id}`, { method: 'DELETE' }), { ...inv, success: 'Customer data deleted', onDone: onBack })
  if (q.isLoading) return <Loading />
  if (q.error || !q.data) return <Empty title="Conversation not found" action={<Button variant="secondary" onClick={onBack}>Back</Button>} />
  const { conversation: c, customer, messages, lead, tool_log } = q.data
  const human = c.assignee === 'human'
  return (
    <div className="flex h-full">
      <div className="flex min-w-0 flex-1 flex-col">
        <div className="flex flex-wrap items-center gap-2 border-b border-white/[0.07] px-4 py-2.5">
          <button onClick={onBack} aria-label="Back" className="rounded-lg p-1.5 text-slate-400 hover:bg-white/10 md:hidden"><ArrowLeft className="h-4 w-4" /></button>
          <button onClick={() => setPanel(!panel)} className="min-w-0 flex-1 text-left xl:pointer-events-none">
            <p className="truncate text-sm font-semibold text-white">{customer.name || customer.phone}</p>
            <p className="text-xs text-slate-500">{customer.phone} · {LANG[customer.language] ?? '—'} · {c.channel}</p>
          </button>
          {c.status === 'open' ? <>
            {human ? <Button size="sm" variant="secondary" loading={act.isPending} onClick={() => act.mutate('release')}><Bot className="h-3.5 w-3.5" />Hand back to AI</Button>
              : <Button size="sm" loading={act.isPending} onClick={() => act.mutate('takeover')}><Hand className="h-3.5 w-3.5" />Take over</Button>}
            {!human && <Button size="sm" variant="secondary" onClick={() => act.mutate(c.ai_paused ? 'resume' : 'pause')}>{c.ai_paused ? <><Play className="h-3.5 w-3.5" />Resume AI</> : <><Pause className="h-3.5 w-3.5" />Pause AI</>}</Button>}
            <Button size="sm" variant="ghost" onClick={() => act.mutate('close')}><CheckCheck className="h-3.5 w-3.5" />Close</Button>
          </> : <Button size="sm" variant="secondary" onClick={() => act.mutate('reopen')}>Reopen</Button>}
        </div>
        {c.escalated && c.status === 'open' && <div className="border-b border-amber-500/20 bg-amber-500/[0.07] px-4 py-2 text-xs text-amber-200">Escalated to your team{c.escalation_reason && <>: {c.escalation_reason}</>}. The AI will stay quiet until you hand the chat back.</div>}
        <div className="flex-1 space-y-2 overflow-y-auto px-4 py-4">
          {messages.map((m: any) => {
            const ours = m.direction === 'out'
            return (
              <div key={m.id} className={cn('flex', ours ? 'justify-end' : 'justify-start')}>
                <div className={cn('max-w-[78%] rounded-2xl px-3.5 py-2 text-sm leading-relaxed', hasTamil(m.body) && 'tamil',
                  !ours ? 'rounded-bl-md bg-ink-700 text-slate-100' : m.sender === 'staff' ? 'rounded-br-md bg-amber-500/15 text-amber-50' : m.sender === 'system' ? 'rounded-br-md bg-emerald-500/10 text-emerald-50' : 'rounded-br-md bg-brand-500/20 text-slate-50')}>
                  {ours && <p className="mb-0.5 text-[10px] font-semibold uppercase tracking-wide opacity-60">{m.sender === 'staff' ? m.staff_name || 'Staff' : m.sender === 'system' ? 'System' : 'AI agent'}</p>}
                  {m.type === 'image' && m.media?.link && <img src={m.media.link} alt="" loading="lazy" className="mb-1.5 max-h-40 rounded-lg object-cover" />}
                  {m.type !== 'text' && m.type !== 'image' && <Badge className="mb-1">{m.type}</Badge>}
                  <p className="whitespace-pre-wrap break-words">{m.body ? waText(m.body) : m.media ? `[${m.type}]` : ''}</p>
                  <p className="mt-1 flex items-center justify-end gap-1.5 text-[10px] opacity-55">
                    {m.meta?.flagged && <span className="rounded bg-rose-500/30 px-1 text-rose-100">flagged: {m.meta.flagged.replace(/_/g, ' ')}</span>}
                    {time(m.created_at)}{ours && <span className={cn(m.status === 'failed' && 'font-semibold text-rose-300')} title={m.error || undefined}>· {m.status}</span>}
                  </p>
                  {m.status === 'failed' && m.error && <p className="mt-1 text-[11px] text-rose-300">{m.error}</p>}
                </div>
              </div>
            )
          })}
          <div ref={end} />
        </div>
        {c.status === 'open' && can('handle') && (
          !customer.opted_in ? <p className="border-t border-white/[0.07] px-4 py-3 text-xs text-rose-300">This customer opted out (sent STOP). You cannot message them until they send START.</p>
          : c.window_open ? (
            <form onSubmit={(e) => { e.preventDefault(); if (text.trim()) send.mutate(text.trim()) }} className="flex items-end gap-2 border-t border-white/[0.07] p-3">
              <textarea value={text} onChange={(e) => setText(e.target.value)} rows={1} maxLength={4000} placeholder={human ? 'Reply as your team…' : 'Reply as your team (this takes over from the AI)…'} aria-label="Reply"
                onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); if (text.trim()) send.mutate(text.trim()) } }} className="field max-h-32 min-h-[40px] resize-none" />
              <Button type="submit" loading={send.isPending} disabled={!text.trim()}><Send className="h-4 w-4" /></Button>
            </form>
          ) : (
            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-white/[0.07] px-4 py-3 text-xs text-slate-400">
              <span>WhatsApp's 24-hour reply window has closed. Only approved template messages can be sent.</span>
              <Button size="sm" variant="secondary" onClick={() => setTpl(true)}>Send template</Button>
            </div>
          ))}
      </div>
      <aside className={cn('w-72 shrink-0 space-y-5 overflow-y-auto border-l border-white/[0.07] p-4 xl:block', panel ? 'absolute inset-y-0 right-0 z-10 block bg-ink-850' : 'hidden')}>
        <section>
          <h4 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-500">Customer</h4>
          <dl className="space-y-1.5 text-sm">
            <Row k="Name" v={customer.name || '—'} /><Row k="Phone" v={customer.phone} /><Row k="Language" v={LANG[customer.language] ?? '—'} />
            <Row k="Consent" v={customer.opted_in ? 'Opted in' : 'Opted out'} /><Row k="First seen" v={when(customer.created_at)} />
          </dl>
        </section>
        <section>
          <h4 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-slate-500">Lead</h4>
          {lead ? <dl className="space-y-1.5 text-sm">
            <div className="flex items-center justify-between"><dt className="text-slate-500">Status</dt><dd><StatusBadge status={lead.status} /></dd></div>
            <Row k="Intent" v={lead.intent} /><Row k="Budget" v={lead.budget_max ? `up to ${inr(lead.budget_max)}` : '—'} /><Row k="Location" v={lead.location || '—'} />
            <Row k="BHK" v={lead.bhk ?? '—'} /><Row k="Score" v={`${lead.score}/100`} />
          </dl> : <p className="text-xs text-slate-500">No lead captured yet.</p>}
        </section>
        <section>
          <h4 className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500"><Wrench className="h-3 w-3" />Agent actions</h4>
          {tool_log.length === 0 && <p className="text-xs text-slate-500">No tool calls in this chat.</p>}
          <ul className="space-y-1.5">{tool_log.slice(0, 12).map((t: any, i: number) => (
            <li key={i} className="flex items-center justify-between gap-2 text-xs"><span className="truncate font-mono text-slate-300">{t.tool}</span><span className="flex shrink-0 items-center gap-1.5 text-slate-500">{t.duration_ms}ms<StatusBadge status={t.status} /></span></li>
          ))}</ul>
        </section>
        {can('manage_data') && <Button variant="danger" size="sm" className="w-full" onClick={() => setConfirmDelete(true)}><Trash2 className="h-3.5 w-3.5" />Delete customer data</Button>}
      </aside>
      <TemplateModal open={tpl} onClose={() => setTpl(false)} convId={id} />
      <Modal open={confirmDelete} onClose={() => setConfirmDelete(false)} title="Delete this customer's data?">
        <p className="text-sm text-slate-300">This permanently deletes {customer.name || customer.phone}'s profile, all conversations and messages, leads and appointments. This cannot be undone.</p>
        <div className="mt-6 flex justify-end gap-2"><Button variant="secondary" onClick={() => setConfirmDelete(false)}>Cancel</Button><Button variant="danger" loading={del.isPending} onClick={() => del.mutate(undefined)}>Delete permanently</Button></div>
      </Modal>
    </div>
  )
}

const Row = ({ k, v }: { k: string; v: any }) => <div className="flex justify-between gap-3"><dt className="text-slate-500">{k}</dt><dd className="truncate text-right text-slate-200">{v}</dd></div>

function TemplateModal({ open, onClose, convId }: { open: boolean; onClose: () => void; convId: string }) {
  const t = useApi<any>(open ? '/api/whatsapp/templates' : null)
  const [name, setName] = useState('')
  const [params, setParams] = useState('')
  const approved = (t.data?.templates ?? []).filter((x: any) => x.status === 'APPROVED')
  const chosen = approved.find((x: any) => x.name === name)
  const send = useAct(() => api(`/api/conversations/${convId}/template`, { body: { name, language: chosen?.language ?? 'en', params: params.split('\n').map((s) => s.trim()).filter(Boolean) } }),
    { invalidate: ['/api/conversations'], success: 'Template sent to WhatsApp', onDone: onClose })
  return (
    <Modal open={open} onClose={onClose} title="Send an approved template">
      {t.isLoading ? <Loading /> : t.error ? <p className="text-sm text-rose-300">{(t.error as Error).message}</p> : !t.data?.connected ? <p className="text-sm text-slate-400">Connect a WhatsApp account first.</p>
        : approved.length === 0 ? <p className="text-sm text-slate-400">No approved templates were found in your WhatsApp Business account. Create one in Meta WhatsApp Manager.</p> : (
          <div className="space-y-4">
            <label className="block"><span className="label">Template</span><Select value={name} onChange={(e) => setName(e.target.value)}><option value="">Choose…</option>{approved.map((x: any) => <option key={`${x.name}-${x.language}`} value={x.name}>{x.name} ({x.language}, {x.category})</option>)}</Select></label>
            <label className="block"><span className="label">Body variables — one per line, in order ({'{{1}}, {{2}}'}…)</span><textarea value={params} onChange={(e) => setParams(e.target.value)} className="field min-h-[80px]" /></label>
            <div className="flex justify-end gap-2"><Button variant="secondary" onClick={onClose}>Cancel</Button><Button disabled={!name} loading={send.isPending} onClick={() => send.mutate(undefined)}>Send</Button></div>
          </div>
        )}
    </Modal>
  )
}
