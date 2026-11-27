const BASE = (import.meta.env.VITE_API_URL as string | undefined)?.replace(/\/$/, '') || ''

const TOKEN_KEY = 'tnai.token'
const TENANT_KEY = 'tnai.tenant'
export const store = {
  get token() { return localStorage.getItem(TOKEN_KEY) },
  set token(v: string | null) { v ? localStorage.setItem(TOKEN_KEY, v) : localStorage.removeItem(TOKEN_KEY) },
  get tenant() { return localStorage.getItem(TENANT_KEY) },
  set tenant(v: string | null) { v ? localStorage.setItem(TENANT_KEY, v) : localStorage.removeItem(TENANT_KEY) },
}

export async function getToken(): Promise<string | null> {
  return store.token
}

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message) }
}

type Opts = { method?: string; body?: unknown; form?: FormData; tenant?: string | null; query?: Record<string, string | number | undefined> }

export async function api<T = any>(path: string, opts: Opts = {}): Promise<T> {
  const headers: Record<string, string> = {}
  const token = await getToken()
  if (token) headers.Authorization = `Bearer ${token}`
  const tenant = opts.tenant === undefined ? store.tenant : opts.tenant
  if (tenant) headers['X-Tenant-ID'] = tenant
  if (opts.body !== undefined) headers['Content-Type'] = 'application/json'
  let url = BASE + path
  if (opts.query) {
    const q = Object.entries(opts.query).filter(([, v]) => v !== undefined && v !== '').map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`)
    if (q.length) url += `?${q.join('&')}`
  }
  let res: Response
  try {
    res = await fetch(url, { method: opts.method || (opts.body !== undefined || opts.form ? 'POST' : 'GET'), headers,
      body: opts.form ?? (opts.body !== undefined ? JSON.stringify(opts.body) : undefined) })
  } catch {
    throw new ApiError(0, 'Cannot reach the server. Check your connection and that the API is running.')
  }
  if (res.status === 401 && token) window.dispatchEvent(new Event('tnai:unauthorized'))
  const text = await res.text()
  const data = text ? safeJson(text) : null
  if (!res.ok) {
    const d = data?.detail
    const msg = typeof d === 'string' ? d : Array.isArray(d) ? d.map((e: any) => `${(e.loc || []).slice(1).join('.')}: ${e.msg}`).join('; ') : `Request failed (${res.status})`
    throw new ApiError(res.status, msg)
  }
  return data as T
}
const safeJson = (t: string) => { try { return JSON.parse(t) } catch { return null } }
