import { useQueryClient } from '@tanstack/react-query'
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api, getToken, store } from './api'

export type TenantRef = { id: string; name: string; slug: string; industry: string; status: string; onboarding_step: number; role: string }
export type Me = { id: string; email: string; full_name: string; is_platform_admin: boolean; tenants: TenantRef[] }

type AuthCtx = {
  me: Me | null; loading: boolean; tenantId: string | null; tenant: TenantRef | null
  login: (email: string, password: string) => Promise<Me>
  register: (email: string, password: string, fullName: string) => Promise<Me | null>
  logout: () => Promise<void>; refresh: () => Promise<Me | null>; selectTenant: (id: string) => void
}
const Ctx = createContext<AuthCtx>(null as unknown as AuthCtx)
export const useAuth = () => useContext(Ctx)

export function AuthProvider({ children }: { children: ReactNode }) {
  const qc = useQueryClient()
  const [me, setMe] = useState<Me | null>(null)
  const [loading, setLoading] = useState(true)
  const [tenantId, setTenantId] = useState<string | null>(store.tenant)

  const refresh = useCallback(async () => {
    if (!(await getToken())) { setMe(null); return null }
    try {
      const m = await api<Me>('/api/me', { tenant: null })
      setMe(m)
      const valid = m.tenants.find((t) => t.id === store.tenant) ?? m.tenants[0]
      store.tenant = valid?.id ?? null
      setTenantId(valid?.id ?? null)
      return m
    } catch { store.token = null; store.tenant = null; setMe(null); setTenantId(null); return null }
  }, [])

  useEffect(() => {
    refresh().finally(() => setLoading(false))
    const onUnauth = () => { store.token = null; setMe(null) }
    window.addEventListener('tnai:unauthorized', onUnauth)
    return () => window.removeEventListener('tnai:unauthorized', onUnauth)
  }, [refresh])

  const value = useMemo<AuthCtx>(() => ({
    me, loading, tenantId, tenant: me?.tenants.find((t) => t.id === tenantId) ?? null, refresh,
    async login(email, password) {
      store.token = (await api<{ access_token: string }>('/api/auth/login', { body: { email, password }, tenant: null })).access_token
      const m = await refresh()
      if (!m) throw new Error('Could not load your account')
      return m
    },
    async register(email, password, fullName) {
      store.token = (await api<{ access_token: string }>('/api/auth/register', { body: { email, password, full_name: fullName }, tenant: null })).access_token
      return refresh()
    },
    async logout() {
      store.token = null; store.tenant = null
      qc.clear(); setMe(null); setTenantId(null)
    },
    selectTenant(id) { store.tenant = id; setTenantId(id); qc.clear() },
  }), [me, loading, tenantId, refresh, qc])

  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}
