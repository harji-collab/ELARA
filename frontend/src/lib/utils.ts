import { clsx, type ClassValue } from 'clsx'
import { twMerge } from 'tailwind-merge'

export const cn = (...a: ClassValue[]) => twMerge(clsx(a))

export function inr(n: number | null | undefined, rent = false): string {
  if (n == null) return '—'
  const s = n >= 1e7 ? `₹${+(n / 1e7).toFixed(2)} Cr` : n >= 1e5 ? `₹${+(n / 1e5).toFixed(2)} L` : `₹${n.toLocaleString('en-IN')}`
  return rent ? `${s}/mo` : s
}
export const num = (n: number | null | undefined) => (n == null ? '—' : n.toLocaleString('en-IN'))
export const pct = (n: number | null | undefined) => (n == null ? '—' : `${n}%`)

export function when(iso?: string | null, opts: Intl.DateTimeFormatOptions = { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' }) {
  return iso ? new Date(iso).toLocaleString('en-IN', opts) : '—'
}
export const day = (iso?: string | null) => when(iso, { day: 'numeric', month: 'short', year: 'numeric' })
export const time = (iso?: string | null) => when(iso, { hour: 'numeric', minute: '2-digit' })

export function ago(iso?: string | null): string {
  if (!iso) return '—'
  const s = (Date.now() - new Date(iso).getTime()) / 1000
  if (s < 60) return 'just now'
  if (s < 3600) return `${Math.floor(s / 60)}m ago`
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`
  return `${Math.floor(s / 86400)}d ago`
}
export const title = (s: string) => s.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase())
export const hasTamil = (s: string) => /[஀-௿]/.test(s)
export const isoDate = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
