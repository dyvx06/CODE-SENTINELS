import type { Severity } from '../api'

export default function Counts({ counts }: { counts: Record<Severity, number> }) {
  const shown = (['high', 'medium', 'low'] as const).filter((s) => counts[s])
  if (!shown.length) return <span className="muted">No problems found</span>
  return (
    <span className="counts">
      {shown.map((s) => <span key={s} className={`severity ${s}`}>{counts[s]} {s}</span>)}
    </span>
  )
}
