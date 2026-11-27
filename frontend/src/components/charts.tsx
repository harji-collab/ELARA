/** Chart tokens. The categorical order is fixed and was checked with the dataviz palette validator
 *  against the dashboard surface (#0E1428): CVD separation, lightness band and contrast all pass. */
export const SERIES = ['#338ced', '#e76624', '#00a888', '#d28e05'] as const
export const GRID = 'rgba(255,255,255,.06)'
export const AXIS = { tick: { fill: '#8492a6', fontSize: 11 }, axisLine: false, tickLine: false } as const
export const TIP = {
  contentStyle: { background: '#131A33', border: '1px solid rgba(255,255,255,.12)', borderRadius: 12, fontSize: 12, boxShadow: '0 12px 32px rgba(0,0,0,.5)' },
  labelStyle: { color: '#94a3b8', marginBottom: 4 }, itemStyle: { color: '#e2e8f0', padding: 0 }, cursor: { fill: 'rgba(255,255,255,.04)', stroke: 'rgba(255,255,255,.18)' },
} as const

export function Legend({ items }: { items: [string, string][] }) {
  return <div className="flex flex-wrap gap-4 text-xs text-slate-300">{items.map(([label, color]) => <span key={label} className="flex items-center gap-1.5"><span className="h-2.5 w-2.5 rounded-sm" style={{ background: color }} />{label}</span>)}</div>
}

/** Horizontal single-hue bars with direct value labels — for ranked categories. */
export function RankBars({ rows, color = SERIES[0] }: { rows: { label: string; value: number; sub?: string }[]; color?: string }) {
  const max = Math.max(1, ...rows.map((r) => r.value))
  return (
    <ul className="space-y-2.5">
      {rows.map((r) => (
        <li key={r.label} title={`${r.label}: ${r.value}`}>
          <div className="mb-1 flex items-baseline justify-between gap-3 text-xs"><span className="truncate text-slate-300">{r.label}{r.sub && <span className="text-slate-500"> · {r.sub}</span>}</span><span className="font-medium tabular-nums text-slate-100">{r.value.toLocaleString('en-IN')}</span></div>
          <div className="h-2 rounded bg-white/[0.06]"><div className="h-full rounded" style={{ width: `${(r.value / max) * 100}%`, background: color, minWidth: r.value ? 4 : 0 }} /></div>
        </li>
      ))}
    </ul>
  )
}
