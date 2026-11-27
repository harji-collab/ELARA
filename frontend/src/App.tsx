import { lazy, Suspense, type ReactNode } from 'react'
import { Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { Loading } from './components/ui'
import { useAuth } from './lib/auth'
import AuthPage from './pages/Auth'
import Landing from './pages/Landing'

const Onboarding = lazy(() => import('./pages/Onboarding'))
const DashboardLayout = lazy(() => import('./pages/dashboard/Layout'))
const AdminLayout = lazy(() => import('./pages/admin/Admin'))

function Protected({ children }: { children: ReactNode }) {
  const { me, loading } = useAuth()
  const loc = useLocation()
  if (loading) return <div className="flex min-h-screen items-center justify-center"><Loading /></div>
  if (!me) return <Navigate to="/login" replace state={{ from: loc.pathname }} />
  return <>{children}</>
}

export default function App() {
  return (
    <Suspense fallback={<div className="flex min-h-screen items-center justify-center"><Loading /></div>}>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<AuthPage mode="login" />} />
        <Route path="/register" element={<AuthPage mode="register" />} />
        <Route path="/onboarding" element={<Protected><Onboarding /></Protected>} />
        <Route path="/app/*" element={<Protected><DashboardLayout /></Protected>} />
        <Route path="/admin/*" element={<Protected><AdminLayout /></Protected>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  )
}
