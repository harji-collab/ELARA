import { Check, CheckCheck, RotateCcw, Send } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { cn, hasTamil, time } from '@/lib/utils'

export type ChatMsg = { id: string; direction: 'in' | 'out'; sender?: string; type?: string; body: string; media?: { link?: string } | null; status?: string; created_at?: string }

/** Renders *bold* the way WhatsApp does, without using innerHTML. */
export function waText(body: string): ReactNode[] {
  return body.split(/(\*[^*\n]+\*)/g).map((part, i) => (/^\*[^*\n]+\*$/.test(part) ? <b key={i} className="font-semibold">{part.slice(1, -1)}</b> : part))
}

export function Bubble({ m }: { m: ChatMsg }) {
  const mine = m.direction === 'in' // the customer's side of the phone
  return (
    <div className={cn('flex animate-fade-up', mine ? 'justify-end' : 'justify-start')}>
      <div className={cn('max-w-[84%] rounded-2xl px-3 py-2 text-[13px] leading-relaxed shadow', mine ? 'rounded-br-md bg-[#144D37] text-emerald-50' : 'rounded-bl-md bg-ink-700 text-slate-100',
        hasTamil(m.body) && 'tamil')}>
        {m.type === 'image' && m.media?.link && <img src={m.media.link} alt={m.body} loading="lazy" className="mb-1.5 max-h-44 w-full rounded-lg object-cover" />}
        {m.sender === 'staff' && <p className="mb-0.5 text-[10px] font-semibold uppercase tracking-wide text-amber-300">Staff</p>}
        <p className="whitespace-pre-wrap break-words">{waText(m.body)}</p>
        <p className="mt-0.5 flex items-center justify-end gap-1 text-[10px] text-white/45">
          {m.created_at && time(m.created_at)}
          {!mine && (m.status === 'read' ? <CheckCheck className="h-3 w-3 text-sky-400" /> : m.status === 'delivered' ? <CheckCheck className="h-3 w-3" /> : m.status === 'failed' ? <span className="text-rose-400">failed</span> : <Check className="h-3 w-3" />)}
        </p>
      </div>
    </div>
  )
}

type Props = { title: string; subtitle: string; messages: ChatMsg[]; onSend?: (text: string) => void; onReset?: () => void; sending?: boolean; suggestions?: string[]; className?: string; footer?: ReactNode; hideScrollbar?: boolean }

export function ChatPhone({ title, subtitle, messages, onSend, onReset, sending, suggestions, className, footer, hideScrollbar }: Props) {
  const [text, setText] = useState('')
  const history = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const container = history.current
    if (container) container.scrollTop = container.scrollHeight
  }, [messages.length, sending])
  const submit = (t: string) => { if (t.trim() && onSend && !sending) { onSend(t.trim()); setText('') } }
  return (
    <div className={cn('flex h-[620px] w-full max-w-[400px] flex-col overflow-hidden rounded-[28px] border border-white/10 bg-ink-900 shadow-2xl shadow-black/50', className)}>
      <div className="flex items-center gap-3 border-b border-white/[0.07] bg-ink-800 px-4 py-3">
        <div className="flex h-9 w-9 items-center justify-center rounded-full bg-gradient-to-br from-brand-500 to-violet-500 text-sm font-semibold text-white">{title.slice(0, 1)}</div>
        <div className="min-w-0 flex-1"><p className="truncate text-sm font-semibold text-white">{title}</p><p className="truncate text-[11px] text-slate-400">{subtitle}</p></div>
        {onReset && <button onClick={onReset} title="Start a new chat" aria-label="Start a new chat" className="rounded-lg p-2 text-slate-400 hover:bg-white/10 hover:text-white"><RotateCcw className="h-4 w-4" /></button>}
      </div>
      <div ref={history} className={cn('chat-history min-h-0 flex-1 space-y-2 overflow-y-auto overscroll-y-auto bg-[radial-gradient(ellipse_at_top,rgba(79,124,255,.07),transparent_60%)] px-3 py-4', hideScrollbar && 'scrollbar-hidden')}>
        {messages.length === 0 && <p className="px-6 pt-10 text-center text-xs text-slate-500">Send a message to start. Try Tamil, Tanglish or English.</p>}
        {messages.map((m) => <Bubble key={m.id} m={m} />)}
        {sending && <div className="flex justify-start"><div className="flex gap-1 rounded-2xl rounded-bl-md bg-ink-700 px-4 py-3">{[0, 1, 2].map((i) => <span key={i} className="h-1.5 w-1.5 animate-pulse-dot rounded-full bg-slate-400" style={{ animationDelay: `${i * 0.2}s` }} />)}</div></div>}
      </div>
      {suggestions && suggestions.length > 0 && onSend && (
        <div className="flex gap-1.5 overflow-x-auto border-t border-white/[0.07] px-3 py-2">
          {suggestions.map((s) => <button key={s} onClick={() => submit(s)} disabled={sending} className={cn('shrink-0 rounded-full border border-white/10 bg-white/5 px-3 py-1 text-[11px] text-slate-300 transition hover:bg-white/10 disabled:opacity-40', hasTamil(s) && 'tamil')}>{s}</button>)}
        </div>
      )}
      {onSend && (
        <form onSubmit={(e) => { e.preventDefault(); submit(text) }} className="flex items-center gap-2 border-t border-white/[0.07] bg-ink-800 p-3">
          <input value={text} onChange={(e) => setText(e.target.value)} maxLength={2000} placeholder="Type a message" aria-label="Message" className="field h-10 rounded-full px-4" />
          <button type="submit" disabled={!text.trim() || sending} aria-label="Send" className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-emerald-600 text-white transition hover:bg-emerald-500 disabled:opacity-40"><Send className="h-4 w-4" /></button>
        </form>
      )}
      {footer}
    </div>
  )
}
