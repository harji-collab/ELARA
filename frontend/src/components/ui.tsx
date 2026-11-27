import { useMutation, useQuery, useQueryClient, type UseQueryOptions } from '@tanstack/react-query'
import { AlertTriangle, CheckCircle2, Inbox, Loader2, X } from 'lucide-react'
import { createContext, useCallback, useContext, useEffect, useState, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from 'react'
import { api, ApiError } from '@/lib/api'
import { useAuth } from '@/lib/auth'
import { cn } from '@/lib/utils'

// ------------------------------------------------------------------ data hooks
export function useApi<T = any>(path: string | null, query?: Record<string, string | number | undefined>, opts?: Partial<UseQueryOptions<T>>) {
  const { tenantId } = useAuth()
  return useQuery<T>({ queryKey: [tenantId, path, query], queryFn: () => api<T>(path!, { query }), enabled: !!path, ...opts })
}

/** Mutation that shows a toast on error/success and refreshes the given query paths. */
export function useAct<V = any, R = any>(fn: (v: V) => Promise<R>, o: { invalidate?: string[]; success?: string; onDone?: (r: R) => void } = {}) {
  const qc = useQueryClient()
  const toast = useToast()
  return useMutation<R, Error, V>({
    mutationFn: fn,
    onSuccess: (r) => {
      if (o.success) toast(o.success, 'ok')
      qc.invalidateQueries({ predicate: (q) => !o.invalidate || o.invalidate.some((p) => String(q.queryKey[1]).startsWith(p)) })
      o.onDone?.(r)
    },
    onError: (e) => toast(e instanceof ApiError || e instanceof Error ? e.message : 'Something went wrong', 'err'),
  })
}

// ------------------------------------------------------------------ toast
type Toast = { id: number; msg: string; kind: 'ok' | 'err' }
const ToastCtx = createContext<(msg: string, kind?: 'ok' | 'err') => void>(() => {})
export const useToast = () => useContext(ToastCtx)
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([])
  const push = useCallback((msg: string, kind: 'ok' | 'err' = 'ok') => {
    const id = Date.now() + Math.random()
    setItems((x) => [...x.slice(-3), { id, msg, kind }])
    setTimeout(() => setItems((x) => x.filter((t) => t.id !== id)), kind === 'err' ? 6500 : 3200)
  }, [])
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="pointer-events-none fixed bottom-4 right-4 z-[100] flex w-[min(92vw,380px)] flex-col gap-2" role="status" aria-live="polite">
        {items.map((t) => (
          <div key={t.id} className={cn('glass pointer-events-auto flex animate-fade-up items-start gap-2.5 rounded-xl px-4 py-3 text-sm shadow-2xl',
            t.kind === 'err' ? 'border-rose-500/40 text-rose-100' : 'border-emerald-500/30 text-slate-100')}>
            {t.kind === 'err' ? <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" /> : <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-emerald-400" />}
            <span>{t.msg}</span>
          </div>
        ))}
      </div>
    </ToastCtx.Provider>
  )
}

// ------------------------------------------------------------------ primitives
type BtnProps = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'secondary' | 'ghost' | 'danger'; size?: 'sm' | 'md' | 'lg'; loading?: boolean }
export function Button({ variant = 'primary', size = 'md', loading, className, children, disabled, ...p }: BtnProps) {
  return (
    <button {...p} disabled={disabled || loading} className={cn(
      'inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-lg font-medium transition active:scale-[.98] disabled:pointer-events-none disabled:opacity-50',
      size === 'sm' ? 'h-8 px-3 text-xs' : size === 'lg' ? 'h-12 px-6 text-base' : 'h-9 px-4 text-sm',
      variant === 'primary' && 'bg-gradient-to-r from-brand-500 to-violet-500 text-white shadow-lg shadow-brand-500/20 hover:brightness-110',
      variant === 'secondary' && 'border border-white/10 bg-white/5 text-slate-100 hover:bg-white/10',
      variant === 'ghost' && 'text-slate-300 hover:bg-white/5 hover:text-white',
      variant === 'danger' && 'border border-rose-500/30 bg-rose-500/10 text-rose-200 hover:bg-rose-500/20', className)}>
      {loading && <Loader2 className="h-4 w-4 animate-spin" />}{children}
    </button>
  )
}

export const Input = ({ className, ...p }: InputHTMLAttributes<HTMLInputElement>) => <input {...p} className={cn('field', className)} />
export const Textarea = ({ className, ...p }: TextareaHTMLAttributes<HTMLTextAreaElement>) => <textarea {...p} className={cn('field min-h-[84px] resize-y', className)} />
export const Select = ({ className, children, ...p }: SelectHTMLAttributes<HTMLSelectElement>) => <select {...p} className={cn('field appearance-none pr-8', className)}>{children}</select>

export function Field({ label, hint, children, className }: { label: string; hint?: string; children: ReactNode; className?: string }) {
  return <label className={cn('block', className)}><span className="label">{label}</span>{children}{hint && <span className="mt-1 block text-xs text-slate-500">{hint}</span>}</label>
}

export function Switch({ checked, onChange, label, disabled }: { checked: boolean; onChange: (v: boolean) => void; label: string; disabled?: boolean }) {
  return (
    <button type="button" role="switch" aria-checked={checked} aria-label={label} disabled={disabled} onClick={() => onChange(!checked)}
      className={cn('relative h-6 w-11 shrink-0 rounded-full transition disabled:opacity-40', checked ? 'bg-brand-500' : 'bg-white/15')}>
      <span className={cn('absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-all', checked ? 'left-[22px]' : 'left-0.5')} />
    </button>
  )
}

const TONES = {
  gray: 'bg-white/5 text-slate-300 border-white/10', blue: 'bg-brand-500/10 text-brand-300 border-brand-500/25',
  green: 'bg-emerald-500/10 text-emerald-300 border-emerald-500/25', amber: 'bg-amber-500/10 text-amber-300 border-amber-500/25',
  red: 'bg-rose-500/10 text-rose-300 border-rose-500/25', violet: 'bg-violet-500/10 text-violet-300 border-violet-500/25',
}
export type Tone = keyof typeof TONES
export function Badge({ tone = 'gray', children, className }: { tone?: Tone; children: ReactNode; className?: string }) {
  return <span className={cn('inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-medium', TONES[tone], className)}>{children}</span>
}
const STATUS_TONE: Record<string, Tone> = {
  active: 'green', connected: 'green', indexed: 'green', confirmed: 'green', won: 'green', delivered: 'green', read: 'green', approved: 'green', ok: 'green', open: 'blue',
  new: 'blue', sent: 'blue', trialing: 'blue', processing: 'blue', contacted: 'blue', qualified: 'violet', site_visit: 'violet', ai: 'violet', simulated: 'amber',
  pending: 'amber', pending_approval: 'amber', onboarding: 'amber', unverified: 'amber', requested: 'amber', past_due: 'amber', human: 'amber', queued: 'amber',
  failed: 'red', error: 'red', suspended: 'red', lost: 'red', cancelled: 'red', denied: 'red', revoked: 'red', timeout: 'red', rejected: 'red',
}
export const StatusBadge = ({ status }: { status: string }) => <Badge tone={STATUS_TONE[status] ?? 'gray'}>{status.replace(/_/g, ' ')}</Badge>

export function Card({ className, children, title, action, desc }: { className?: string; children?: ReactNode; title?: string; desc?: string; action?: ReactNode }) {
  return (
    <section className={cn('card p-5', className)}>
      {(title || action) && (
        <div className="mb-4 flex items-start justify-between gap-3">
          <div><h3 className="text-sm font-semibold text-white">{title}</h3>{desc && <p className="mt-0.5 text-xs text-slate-400">{desc}</p>}</div>
          {action}
        </div>
      )}
      {children}
    </section>
  )
}

export function PageHeader({ title, desc, children }: { title: string; desc?: string; children?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div><h1 className="text-xl font-semibold tracking-tight text-white sm:text-2xl">{title}</h1>{desc && <p className="mt-1 max-w-2xl text-sm text-slate-400">{desc}</p>}</div>
      <div className="flex flex-wrap items-center gap-2">{children}</div>
    </div>
  )
}

export const Spinner = ({ className }: { className?: string }) => <Loader2 className={cn('h-5 w-5 animate-spin text-brand-400', className)} />
export const Loading = () => <div className="flex h-48 items-center justify-center"><Spinner /></div>
export function ErrorBox({ error }: { error: unknown }) {
  const e = error as ApiError
  return (
    <div className="card flex items-start gap-3 border-rose-500/25 p-4 text-sm text-rose-200">
      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
      <div>{e?.status === 402 ? <><b>Not in your plan.</b> {e.message}</> : e?.message || 'Could not load this section.'}</div>
    </div>
  )
}
export function Empty({ title, desc, action, icon }: { title: string; desc?: string; action?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-14 text-center">
      <div className="mb-3 rounded-xl border border-white/10 bg-white/5 p-3 text-slate-400">{icon ?? <Inbox className="h-5 w-5" />}</div>
      <p className="text-sm font-medium text-slate-200">{title}</p>
      {desc && <p className="mt-1 max-w-sm text-xs text-slate-500">{desc}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}
/** Renders loading / error / content for a query in one place. */
export function Query<T>({ q, children }: { q: { isLoading: boolean; error: unknown; data: T | undefined }; children: (d: T) => ReactNode }) {
  if (q.isLoading) return <Loading />
  if (q.error) return <ErrorBox error={q.error} />
  return q.data === undefined ? null : <>{children(q.data)}</>
}

export function Modal({ open, onClose, title, children, wide }: { open: boolean; onClose: () => void; title: string; children: ReactNode; wide?: boolean }) {
  useEffect(() => {
    if (!open) return
    const h = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', h)
    return () => window.removeEventListener('keydown', h)
  }, [open, onClose])
  if (!open) return null
  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-black/60 p-0 backdrop-blur-sm sm:items-center sm:p-4" onMouseDown={onClose}>
      <div role="dialog" aria-modal="true" aria-label={title} onMouseDown={(e) => e.stopPropagation()}
        className={cn('max-h-[92vh] w-full animate-fade-up overflow-y-auto rounded-t-2xl border border-white/10 bg-ink-850 p-6 shadow-2xl sm:rounded-2xl', wide ? 'sm:max-w-2xl' : 'sm:max-w-md')}>
        <div className="mb-5 flex items-center justify-between">
          <h2 className="text-base font-semibold text-white">{title}</h2>
          <button onClick={onClose} aria-label="Close" className="rounded-md p-1 text-slate-400 hover:bg-white/10 hover:text-white"><X className="h-4 w-4" /></button>
        </div>
        {children}
      </div>
    </div>
  )
}

export function Tabs<T extends string>({ value, onChange, items }: { value: T; onChange: (v: T) => void; items: { id: T; label: string; count?: number }[] }) {
  return (
    <div className="flex gap-1 overflow-x-auto rounded-xl border border-white/[0.07] bg-ink-900 p-1" role="tablist">
      {items.map((t) => (
        <button key={t.id} role="tab" aria-selected={value === t.id} onClick={() => onChange(t.id)}
          className={cn('whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-medium transition', value === t.id ? 'bg-white/10 text-white' : 'text-slate-400 hover:text-slate-200')}>
          {t.label}{t.count != null && <span className="ml-1.5 text-slate-500">{t.count}</span>}
        </button>
      ))}
    </div>
  )
}

export function Stat({ label, value, sub, icon, tone = 'blue' }: { label: string; value: ReactNode; sub?: string; icon?: ReactNode; tone?: 'blue' | 'violet' | 'green' | 'amber' }) {
  const c = { blue: 'text-brand-400 bg-brand-500/10', violet: 'text-violet-400 bg-violet-500/10', green: 'text-emerald-400 bg-emerald-500/10', amber: 'text-amber-400 bg-amber-500/10' }[tone]
  return (
    <div className="card p-4 transition hover:border-white/15">
      <div className="flex items-center justify-between">
        <p className="text-xs font-medium text-slate-400">{label}</p>
        {icon && <span className={cn('rounded-lg p-1.5', c)}>{icon}</span>}
      </div>
      <p className="mt-2 text-2xl font-semibold tracking-tight text-white">{value}</p>
      {sub && <p className="mt-1 text-xs text-slate-500">{sub}</p>}
    </div>
  )
}

export function Table({ head, children, empty }: { head: string[]; children: ReactNode; empty?: boolean }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] border-collapse">
        <thead><tr className="border-b border-white/[0.07]">{head.map((h) => <th key={h} className="th">{h}</th>)}</tr></thead>
        <tbody className="divide-y divide-white/[0.05]">{children}</tbody>
      </table>
      {empty && <Empty title="Nothing here yet" />}
    </div>
  )
}

export function SimNotice({ children }: { children: ReactNode }) {
  return <div className="flex items-start gap-2 rounded-xl border border-amber-500/25 bg-amber-500/[0.07] px-3.5 py-2.5 text-xs text-amber-200"><AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" /><div>{children}</div></div>
}
