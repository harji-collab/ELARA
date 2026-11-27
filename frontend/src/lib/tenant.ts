import { useApi } from '@/components/ui'

export type TenantInfo = {
  tenant: any; role: string; capabilities: string[]; config: any; unread_notifications: number
  usage: { plan: any; conversations_used: number; conversation_limit: number; percent: number; limit_reached: boolean; entitled: boolean; entitlement_reason: string
    estimated_ai_cost_usd: number; input_tokens: number; output_tokens: number; llm_calls: number; includes_simulated_usage: boolean; staff_count: number; document_count: number }
  llm: { provider: string; simulated: boolean }
}
export function useTenant() {
  const q = useApi<TenantInfo>('/api/tenant', undefined, { refetchInterval: 30_000 })
  const can = (cap: string) => !!q.data?.capabilities.includes(cap)
  const feature = (f: string) => !!q.data?.usage.plan.features?.[f]
  return { ...q, info: q.data, can, feature }
}
