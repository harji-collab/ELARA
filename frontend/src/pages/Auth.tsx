import { ArrowLeft } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { Logo } from '@/components/Logo'
import { Button, Field, Input } from '@/components/ui'
import { useAuth, type Me } from '@/lib/auth'

export const homeFor = (m: Me) => {
  const t = m.tenants[0]
  if (!t) return m.is_platform_admin ? '/admin' : '/onboarding'
  return t.status === 'onboarding' && ['owner', 'admin'].includes(t.role) ? '/onboarding' : '/app'
}

export default function AuthPage({ mode }: { mode: 'login' | 'register' }) {
  const { me, login, register } = useAuth()
  const nav = useNavigate()
  const [f, setF] = useState({ email: '', password: '', name: '' })
  const [err, setErr] = useState('')
  const [info, setInfo] = useState('')
  const [busy, setBusy] = useState(false)
  if (me && !busy) return <Navigate to={homeFor(me)} replace />

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setErr(''); setInfo(''); setBusy(true)
    try {
      const m = mode === 'login' ? await login(f.email, f.password) : await register(f.email, f.password, f.name)
      if (!m) setInfo('Check your email to confirm your account, then log in.')
      else nav(homeFor(m), { replace: true })
    } catch (e: any) { setErr(e.message || 'Something went wrong') } finally { setBusy(false) }
  }
  const isLogin = mode === 'login'
  return (
    <div className="relative flex min-h-screen items-center justify-center px-4 py-10">
      <div className="pointer-events-none absolute inset-0 bg-grid" />
      <div className="pointer-events-none absolute left-1/2 top-1/4 h-80 w-[560px] -translate-x-1/2 rounded-full bg-brand-500/15 blur-[120px]" />
      <div className="relative w-full max-w-md">
        <Link to="/" className="mb-6 inline-flex items-center gap-1.5 text-xs text-slate-400 hover:text-white"><ArrowLeft className="h-3.5 w-3.5" /> Back to home</Link>
        <div className="glass rounded-2xl p-7 shadow-2xl">
          <Logo />
          <h1 className="mt-6 text-xl font-semibold text-white">{isLogin ? 'Welcome back' : 'Create your account'}</h1>
          <p className="mt-1 text-sm text-slate-400">{isLogin ? 'Log in to manage your AI agent.' : 'Start your 14-day free trial. No card required.'}</p>
          <form onSubmit={submit} className="mt-6 space-y-4">
            {!isLogin && <Field label="Your name"><Input required maxLength={120} autoComplete="name" value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} placeholder="Karthik Raja" /></Field>}
            <Field label="Email"><Input required type="email" autoComplete="email" value={f.email} onChange={(e) => setF({ ...f, email: e.target.value })} placeholder="you@business.com" /></Field>
            <Field label="Password" hint={isLogin ? undefined : 'At least 8 characters.'}>
              <Input required type="password" minLength={8} autoComplete={isLogin ? 'current-password' : 'new-password'} value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} />
            </Field>
            {err && <p role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-200">{err}</p>}
            {info && <p className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-sm text-emerald-200">{info}</p>}
            <Button type="submit" loading={busy} className="w-full" size="lg">{isLogin ? 'Log in' : 'Create account'}</Button>
          </form>
          <p className="mt-5 text-center text-sm text-slate-400">
            {isLogin ? <>New here? <Link to="/register" className="font-medium text-brand-400 hover:text-brand-300">Create an account</Link></>
              : <>Already registered? <Link to="/login" className="font-medium text-brand-400 hover:text-brand-300">Log in</Link></>}
          </p>
        </div>
        <p className="mt-4 text-center text-xs text-slate-500">Local API sign-in for this development environment.</p>
      </div>
    </div>
  )
}
