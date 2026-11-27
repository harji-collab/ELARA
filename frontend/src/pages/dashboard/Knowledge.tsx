import { FileText, HelpCircle, Pencil, RefreshCw, Search, Trash2, UploadCloud } from 'lucide-react'
import { useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { Badge, Button, Card, Empty, Field, Input, Modal, PageHeader, Query, SimNotice, StatusBadge, Table, Tabs, Textarea, useAct, useApi } from '@/components/ui'
import { api } from '@/lib/api'
import { useTenant } from '@/lib/tenant'
import { ago, cn } from '@/lib/utils'

export default function Knowledge({ embedded }: { embedded?: boolean }) {
  const { can } = useTenant()
  const [tab, setTab] = useState<'docs' | 'faqs' | 'test'>('docs')
  const q = useApi<any>('/api/kb/documents', undefined, { refetchInterval: (query: any) => (query.state.data?.documents.some((d: any) => ['pending', 'processing'].includes(d.status)) ? 1500 : false) as any })
  const [faq, setFaq] = useState<any | null>(null)
  const [drag, setDrag] = useState(false)
  const file = useRef<HTMLInputElement>(null)
  const inv = { invalidate: ['/api/kb', '/api/tenant'] }
  const upload = useAct(async (files: FileList) => { for (const f of Array.from(files)) { const form = new FormData(); form.append('file', f); await api('/api/kb/upload', { form }) } }, { ...inv, success: 'Uploaded. Indexing started.' })
  const del = useAct((id: string) => api(`/api/kb/documents/${id}`, { method: 'DELETE' }), { ...inv, success: 'Removed from knowledge base' })
  const reindex = useAct((id: string) => api(`/api/kb/documents/${id}/reindex`, { method: 'POST' }), { ...inv, success: 'Re-indexing started' })
  const manage = can('manage_agent')
  return (
    <div>
      {!embedded && <PageHeader title="Knowledge base" desc="What your agent is allowed to know. It retrieves the relevant passage from here before answering a business question." />}
      <Query q={q}>{(d) => {
        const docs = d.documents.filter((x: any) => x.kind !== 'faq'), faqs = d.documents.filter((x: any) => x.kind === 'faq')
        return (
          <div className="space-y-4">
            {d.embedder.simulated && <SimNotice><b>Keyword-based retrieval in use.</b> Without a Gemini API key the index matches on shared words, not meaning. Customers must use similar words to your documents until real embeddings are configured.</SimNotice>}
            <Tabs value={tab} onChange={setTab} items={[{ id: 'docs', label: 'Documents', count: docs.length }, { id: 'faqs', label: 'FAQs', count: faqs.length }, { id: 'test', label: 'Test retrieval' }]} />
            {tab === 'docs' && <>
              {manage && (d.uploads_enabled ? (
                <div onDragOver={(e) => { e.preventDefault(); setDrag(true) }} onDragLeave={() => setDrag(false)} onDrop={(e) => { e.preventDefault(); setDrag(false); e.dataTransfer.files.length && upload.mutate(e.dataTransfer.files) }}
                  className={cn('card flex flex-col items-center border-dashed px-6 py-8 text-center transition', drag && 'border-brand-500 bg-brand-500/5')}>
                  <UploadCloud className="h-7 w-7 text-brand-400" />
                  <p className="mt-3 text-sm font-medium text-white">Drop brochures, price lists or policies here</p>
                  <p className="mt-1 text-xs text-slate-500">PDF, DOCX, TXT, MD or CSV · up to 10 MB each · {docs.filter((x: any) => x.kind === 'file').length}/{d.max_documents} documents used</p>
                  <input ref={file} type="file" multiple hidden accept=".pdf,.docx,.txt,.md,.csv" onChange={(e) => { e.target.files?.length && upload.mutate(e.target.files); e.target.value = '' }} />
                  <Button className="mt-4" variant="secondary" loading={upload.isPending} onClick={() => file.current?.click()}>Choose files</Button>
                </div>
              ) : <Card><p className="text-sm text-slate-300">Document uploads are part of the Professional plan. FAQs are available on every plan. <Link to="/app/billing" className="font-medium text-brand-300">View plans</Link></p></Card>)}
              <Card className="p-0">
                {docs.length === 0 ? <Empty icon={<FileText className="h-5 w-5" />} title="No documents yet" /> : (
                  <Table head={['Document', 'Status', 'Chunks', 'Added', '']}>
                    {docs.map((x: any) => (
                      <tr key={x.id}>
                        <td className="td"><p className="font-medium text-slate-100">{x.title}</p><p className="text-xs text-slate-500">{x.filename === '__profile__' ? 'Generated from your business profile' : x.filename ?? 'Text'}{x.size_bytes ? ` · ${(x.size_bytes / 1024).toFixed(0)} KB` : ''}</p>
                          {x.error && <p className="mt-1 max-w-md text-xs text-rose-300">Indexing error: {x.error}</p>}</td>
                        <td className="td"><StatusBadge status={x.status} /></td>
                        <td className="td">{x.chunk_count}</td>
                        <td className="td whitespace-nowrap text-xs text-slate-500">{ago(x.created_at)}</td>
                        <td className="td whitespace-nowrap text-right">{manage && <>
                          <button onClick={() => reindex.mutate(x.id)} title="Re-index" aria-label={`Re-index ${x.title}`} className="rounded-md p-1.5 text-slate-400 hover:bg-white/10 hover:text-white"><RefreshCw className="h-3.5 w-3.5" /></button>
                          {x.filename !== '__profile__' && <button onClick={() => window.confirm(`Delete "${x.title}"? The agent will stop using it immediately.`) && del.mutate(x.id)} title="Delete" aria-label={`Delete ${x.title}`} className="rounded-md p-1.5 text-slate-400 hover:bg-rose-500/20 hover:text-rose-300"><Trash2 className="h-3.5 w-3.5" /></button>}
                        </>}</td>
                      </tr>))}
                  </Table>)}
              </Card>
              {!embedded && <p className="text-xs text-slate-500">Business name, address, phone and timings are edited in <Link to="/app/settings" className="text-brand-300">Team & settings → Business profile</Link>.</p>}
            </>}
            {tab === 'faqs' && (
              <Card title="Frequently asked questions" desc="Short, exact answers the agent can give word for word." action={manage && <Button size="sm" onClick={() => setFaq({})}>Add FAQ</Button>} >
                {faqs.length === 0 ? <Empty icon={<HelpCircle className="h-5 w-5" />} title="No FAQs yet" desc="Add the questions customers ask most: loans, booking amount, documents, brokerage." /> : (
                  <ul className="divide-y divide-white/[0.05]">{faqs.map((x: any) => (
                    <li key={x.id} className="flex items-start gap-3 py-3">
                      <div className="min-w-0 flex-1"><p className="text-sm font-medium text-slate-100">{x.question}</p><p className="mt-1 whitespace-pre-wrap text-sm text-slate-400">{x.answer}</p>{x.error && <p className="mt-1 text-xs text-rose-300">{x.error}</p>}</div>
                      <StatusBadge status={x.status} />
                      {manage && <span className="flex shrink-0"><button onClick={() => setFaq(x)} aria-label="Edit FAQ" className="rounded-md p-1.5 text-slate-400 hover:bg-white/10 hover:text-white"><Pencil className="h-3.5 w-3.5" /></button>
                        <button onClick={() => window.confirm('Delete this FAQ?') && del.mutate(x.id)} aria-label="Delete FAQ" className="rounded-md p-1.5 text-slate-400 hover:bg-rose-500/20 hover:text-rose-300"><Trash2 className="h-3.5 w-3.5" /></button></span>}
                    </li>))}</ul>)}
              </Card>
            )}
            {tab === 'test' && <TestRetrieval />}
          </div>
        )
      }}</Query>
      {faq && <FaqModal faq={faq} onClose={() => setFaq(null)} />}
    </div>
  )
}

function FaqModal({ faq, onClose }: { faq: any; onClose: () => void }) {
  const [f, setF] = useState({ question: faq.question ?? '', answer: faq.answer ?? '' })
  const save = useAct(() => faq.id ? api(`/api/kb/faqs/${faq.id}`, { method: 'PUT', body: f }) : api('/api/kb/faqs', { body: f }), { invalidate: ['/api/kb'], success: 'FAQ saved and indexed', onDone: onClose })
  return (
    <Modal open onClose={onClose} title={faq.id ? 'Edit FAQ' : 'Add FAQ'}>
      <form onSubmit={(e) => { e.preventDefault(); save.mutate(undefined) }} className="space-y-4">
        <Field label="Question"><Input required minLength={3} maxLength={500} value={f.question} onChange={(e) => setF({ ...f, question: e.target.value })} placeholder="Do you help with home loans?" /></Field>
        <Field label="Answer"><Textarea required maxLength={4000} value={f.answer} onChange={(e) => setF({ ...f, answer: e.target.value })} className="min-h-[120px]" /></Field>
        <div className="flex justify-end gap-2"><Button type="button" variant="secondary" onClick={onClose}>Cancel</Button><Button type="submit" loading={save.isPending}>Save</Button></div>
      </form>
    </Modal>
  )
}

function TestRetrieval() {
  const [query, setQuery] = useState('')
  const [res, setRes] = useState<any[] | null>(null)
  const run = useAct(() => api('/api/kb/search', { body: { query } }), { invalidate: [], onDone: (r) => setRes(r.results) })
  return (
    <Card title="Test retrieval" desc="See exactly which passages the agent would be given for a customer question.">
      <form onSubmit={(e) => { e.preventDefault(); run.mutate(undefined) }} className="flex gap-2">
        <div className="relative flex-1"><Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-500" /><Input required minLength={2} value={query} onChange={(e) => setQuery(e.target.value)} placeholder="e.g. What is the booking amount?" className="pl-9" /></div>
        <Button type="submit" loading={run.isPending}>Search</Button>
      </form>
      {res && (res.length === 0 ? <p className="mt-4 text-sm text-slate-400">Nothing relevant found. The agent would tell the customer it does not have this information.</p> : (
        <ul className="mt-4 space-y-2">{res.map((h, i) => (
          <li key={i} className="rounded-xl border border-white/[0.07] bg-white/[0.02] p-3">
            <div className="mb-1.5 flex items-center justify-between gap-2"><span className="truncate text-xs font-medium text-brand-300">{h.title}</span><Badge>match {(h.score * 100).toFixed(0)}%</Badge></div>
            <p className="whitespace-pre-wrap text-sm text-slate-300">{h.content}</p>
          </li>))}</ul>))}
    </Card>
  )
}
