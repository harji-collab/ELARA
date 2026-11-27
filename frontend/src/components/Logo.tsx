import { Link } from 'react-router-dom'

export function Logo({ to = '/' }: { to?: string }) {
  return (
    <Link to={to} className="flex items-center gap-2.5" aria-label="ELARA Agent home">
      <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-brand-500 to-violet-500 text-sm font-bold text-white shadow-lg shadow-brand-500/30">த</span>
      <span className="text-[15px] font-semibold tracking-tight text-white">ELARA <span className="gradient-text">Agent</span></span>
    </Link>
  )
}
