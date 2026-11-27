import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { ChatPhone, type ChatMsg } from './ChatPhone'
import { useAct, useApi } from './ui'

const SUGGESTIONS = ['Anna, Chennai la 50 lakhs budget ku 2BHK irukka?', 'வேளச்சேரியில் 2 BHK வீடு இருக்கா?', '3 BHK in Adyar', 'Site visit book pannanum naalaiku', 'Home loan help pannuvingala?', 'I want to talk to a person']

export function SimulatorChat({ agentName, phone = '+919000000001' }: { agentName: string; phone?: string }) {
  const qc = useQueryClient()
  const { tenantId } = useAuth()
  const conv = useApi<{ conversation: any; messages: ChatMsg[] }>('/api/simulator/conversation', { phone }, { refetchInterval: 4000 })
  const [pending, setPending] = useState<{ text: string; existingIds: Set<string> } | null>(null)
  const [last, setLast] = useState<any>(null)
  const refresh = () => qc.invalidateQueries({ predicate: (q) => String(q.queryKey[1]).startsWith('/api/') })
  const send = useAct((text: string) => api<{ result: any; conversation: any; messages: ChatMsg[] }>('/api/simulator/message', { body: { phone, text } }), {
    onDone: (r) => {
      if (tenantId) qc.setQueryData([tenantId, '/api/simulator/conversation', { phone }], { conversation: r.conversation, messages: r.messages })
      setLast(r.result)
      setPending(null)
    },
  })
  const reset = useAct(() => api('/api/simulator/reset', { method: 'POST', query: { phone } }), { success: 'Started a new chat', onDone: () => setLast(null) })
  const msgs = [...(conv.data?.messages ?? [])]
  const pendingWasPersisted = pending && msgs.some((m) => !pending.existingIds.has(m.id) && m.direction === 'in' && m.body.trim() === pending.text)
  if (pending && !pendingWasPersisted) msgs.push({ id: 'pending', direction: 'in', body: pending.text })
  const c = conv.data?.conversation
  return (
    <div className="flex flex-col items-center gap-3">
      <ChatPhone title={agentName} subtitle={`Simulated WhatsApp · ${phone}`} messages={msgs} sending={send.isPending} suggestions={SUGGESTIONS}
        className="h-[580px] max-w-[370px]"
        onSend={(t) => { setPending({ text: t, existingIds: new Set((conv.data?.messages ?? []).map((m) => m.id)) }); send.mutate(t, { onError: () => { setPending(null); refresh() } }) }} onReset={() => reset.mutate(undefined)} />
      <div className="w-full max-w-[370px] rounded-xl border border-white/[0.07] bg-ink-900 px-4 py-3 text-xs text-slate-400">
        {!last && !c && 'Nothing sent yet. Messages here use the same agent, tools and database as real WhatsApp chats, but never reach Meta.'}
        {c && <p>Handled by: <b className="text-slate-200">{c.assignee === 'human' ? 'human staff' : c.ai_paused ? 'AI (paused)' : 'AI agent'}</b>{c.escalated && ' · escalated'}</p>}
        {last && <p className="mt-1">Last turn: {last.ai_replied ? <>AI replied{last.language && <> in <b className="text-slate-200">{{ ta: 'Tamil', tanglish: 'Tanglish', en: 'English' }[last.language as string]}</b></>}{last.tools?.length > 0 && <> · tools: <span className="text-brand-300">{last.tools.join(', ')}</span></>}</>
          : <>AI did not reply — <b className="text-amber-300">{String(last.reason).replace(/_/g, ' ')}</b></>}</p>}
      </div>
    </div>
  )
}
