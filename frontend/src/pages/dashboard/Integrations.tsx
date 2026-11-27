import { CheckCircle2, Copy, Database, MessageCircle, RefreshCw, Sparkles, Trash2, XCircle } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Badge, Button, Card, Field, Input, PageHeader, Query, StatusBadge, useAct, useApi, useToast } from '@/components/ui'
import { api } from '@/lib/api'
import { useTenant } from '@/lib/tenant'
import { when } from '@/lib/utils'

export default function Integrations({ embedded }: { embedded?: boolean }) {
  const { can } = useTenant()
  const toast = useToast()
  const q = useApi<any>('/api/integrations/status')
  const [f, setF] = useState({ phone_number_id: '', waba_id: '', access_token: '' })
  const [llmTest, setLlmTest] = useState<any>(null)
  const inv = { invalidate: ['/api/integrations'] }
  const connect = useAct(() => api('/api/integrations/whatsapp', { body: f }), { ...inv, onDone: (r) => { toast(r.status === 'connected' ? 'WhatsApp number verified with Meta' : `Saved, but Meta rejected the credentials: ${r.last_error}`, r.status === 'connected' ? 'ok' : 'err'); if (r.status === 'connected') setF({ phone_number_id: '', waba_id: '', access_token: '' }) } })
  const verify = useAct((id: string) => api(`/api/integrations/whatsapp/${id}/verify`, { method: 'POST' }), { ...inv, onDone: (r) => toast(r.status === 'connected' ? 'Connection verified' : `Verification failed: ${r.last_error}`, r.status === 'connected' ? 'ok' : 'err') })
  const remove = useAct((id: string) => api(`/api/integrations/whatsapp/${id}`, { method: 'DELETE' }), { ...inv, success: 'WhatsApp number disconnected' })
  const test = useAct(() => api('/api/integrations/llm/test', { method: 'POST' }), { invalidate: [], onDone: setLlmTest })
  const manage = can('manage_integrations')
  return (
    <div>
      {!embedded && <PageHeader title="Integrations" desc="Live connection status. Nothing is shown as connected unless a real check succeeded." />}
      <Query q={q}>{(d) => (
        <div className="grid gap-5 xl:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
          <Card title="WhatsApp Business (Meta Cloud API)" desc="Connect your own number. Your access token is encrypted and never shown again."
            action={<Badge tone={d.whatsapp.accounts.some((a: any) => a.status === 'connected') ? 'green' : 'gray'}><MessageCircle className="h-3 w-3" />{d.whatsapp.accounts.some((a: any) => a.status === 'connected') ? 'Connected' : 'Not connected'}</Badge>}>
            {d.whatsapp.accounts.map((a: any) => (
              <div key={a.id} className="mb-3 rounded-xl border border-white/[0.07] bg-white/[0.02] p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div><p className="text-sm font-medium text-white">{a.display_phone || `Phone number ID ${a.phone_number_id}`} {a.verified_name && <span className="text-slate-400">· {a.verified_name}</span>}</p>
                    <p className="text-xs text-slate-500">ID {a.phone_number_id} · WABA {a.waba_id} · last checked {when(a.last_verified_at)}</p></div>
                  <div className="flex items-center gap-1.5"><StatusBadge status={a.status} />
                    {manage && <><Button size="sm" variant="ghost" loading={verify.isPending} onClick={() => verify.mutate(a.id)} aria-label="Re-verify"><RefreshCw className="h-3.5 w-3.5" /></Button>
                      <Button size="sm" variant="ghost" onClick={() => window.confirm('Disconnect this WhatsApp number? The agent will stop receiving its messages.') && remove.mutate(a.id)} aria-label="Disconnect"><Trash2 className="h-3.5 w-3.5" /></Button></>}</div>
                </div>
                {a.last_error && <p className="mt-2 rounded-lg bg-rose-500/10 px-2.5 py-1.5 text-xs text-rose-200">{a.last_error}</p>}
              </div>
            ))}
            {manage && d.whatsapp.accounts.length < d.whatsapp.max_numbers && (
              <form onSubmit={(e) => { e.preventDefault(); connect.mutate(undefined) }} className="grid gap-4 sm:grid-cols-2">
                <Field label="Phone number ID" hint="Meta for Developers → WhatsApp → API Setup"><Input required inputMode="numeric" pattern="\d{5,30}" value={f.phone_number_id} onChange={(e) => setF({ ...f, phone_number_id: e.target.value.trim() })} /></Field>
                <Field label="WhatsApp Business Account ID"><Input required inputMode="numeric" pattern="\d{5,30}" value={f.waba_id} onChange={(e) => setF({ ...f, waba_id: e.target.value.trim() })} /></Field>
                <Field label="Permanent access token" hint="A System User token with whatsapp_business_messaging permission." className="sm:col-span-2"><Input required type="password" autoComplete="off" minLength={20} value={f.access_token} onChange={(e) => setF({ ...f, access_token: e.target.value.trim() })} /></Field>
                <div className="sm:col-span-2"><Button type="submit" loading={connect.isPending}>Verify & connect</Button></div>
              </form>
            )}
            {!manage && d.whatsapp.accounts.length === 0 && <p className="text-sm text-slate-400">Ask an owner or admin to connect WhatsApp.</p>}
            <div className="mt-5 rounded-xl border border-white/[0.07] bg-ink-900 p-4">
              <p className="text-xs font-semibold uppercase tracking-wider text-slate-500">Webhook for your Meta app</p>
              <div className="mt-2 flex items-center gap-2"><code className="min-w-0 flex-1 truncate rounded-lg bg-black/30 px-3 py-2 font-mono text-xs text-slate-200">{d.whatsapp.webhook_url}</code>
                <Button size="sm" variant="secondary" onClick={() => { navigator.clipboard.writeText(d.whatsapp.webhook_url); toast('Webhook URL copied') }}><Copy className="h-3.5 w-3.5" />Copy</Button></div>
              <p className="mt-2 text-xs text-slate-400">Subscribe to the <b>messages</b> field. The verify token and app secret are set by the platform operator.{' '}
                {d.whatsapp.platform_ready ? <span className="text-emerald-300">Platform webhook settings are configured.</span> : <span className="text-amber-300">Platform webhook settings are not configured yet, so live messages cannot be received. The simulator still works.</span>}</p>
            </div>
          </Card>
          <div className="space-y-5">
            <Card title="AI model" action={<StatusBadge status={d.llm.status} />}>
              <Line icon={<Sparkles className="h-4 w-4" />} k="Provider" v={d.llm.simulated ? 'Simulated (rule-based, no API key)' : `${d.llm.provider} · ${d.llm.model}`} />
              <Line icon={<Sparkles className="h-4 w-4" />} k="Embeddings" v={d.embeddings.simulated ? 'Local keyword index (simulated)' : d.embeddings.name} />
              {manage && <Button size="sm" variant="secondary" className="mt-3" loading={test.isPending} onClick={() => test.mutate(undefined)}>Test connection</Button>}
              {llmTest && <p className={`mt-3 flex items-start gap-2 text-xs ${llmTest.ok ? 'text-emerald-300' : 'text-amber-300'}`}>{llmTest.ok ? <CheckCircle2 className="h-4 w-4 shrink-0" /> : <XCircle className="h-4 w-4 shrink-0" />}{llmTest.ok ? `Live call to ${llmTest.provider} succeeded.` : llmTest.detail}</p>}
            </Card>
            <Card title="Database" action={<StatusBadge status={d.database.status} />}>
              <Line icon={<Database className="h-4 w-4" />} k="PostgreSQL" v={d.database.status === 'connected' ? 'Reachable' : 'Unreachable'} />
              <Line icon={<Database className="h-4 w-4" />} k="pgvector" v={d.database.pgvector ? `v${d.database.pgvector}` : 'Not installed'} />
            </Card>
            <Card title="Other services">
              <Line k="Sign-in" v={d.auth.mode === 'supabase' ? 'Supabase Auth' : 'Local development auth'} />
              <Line k="Payments (Razorpay)" v={d.billing.razorpay === 'configured' ? 'Configured' : 'Not configured'} />
            </Card>
          </div>
        </div>
      )}</Query>
    </div>
  )
}
const Line = ({ k, v, icon }: { k: string; v: string; icon?: ReactNode }) => <div className="flex items-center justify-between gap-3 border-b border-white/[0.05] py-2 text-sm last:border-0"><span className="flex items-center gap-2 text-slate-400">{icon}{k}</span><span className="text-right text-slate-200">{v}</span></div>
