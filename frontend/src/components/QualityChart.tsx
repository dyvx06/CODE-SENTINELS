import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import type { ScanSummary } from '../api'

const W = 720
const H = 190
const LEFT = 34
const RIGHT = 20
const TOP = 14
const BOTTOM = 26

const when = (scan: ScanSummary) =>
  new Date(scan.created_at).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

/** Score of one file over its scans. Different files are not comparable, so they are never joined. */
export default function QualityChart({ scans }: { scans: ScanSummary[] }) {
  const navigate = useNavigate()
  const scored = scans.filter((s) => s.score !== null)
  const files = [...new Set(scored.map((s) => s.filename).reverse())]
  const [chosen, setChosen] = useState('')
  const [active, setActive] = useState<number | null>(null)
  const file = files.includes(chosen) ? chosen : files[0]
  const points = scored.filter((s) => s.filename === file)
  if (!files.length) return null

  const x = (i: number) => LEFT + (points.length === 1 ? 0.5 : i / (points.length - 1)) * (W - LEFT - RIGHT)
  const y = (score: number) => TOP + (1 - score / 100) * (H - TOP - BOTTOM)
  const hovered = active === null ? undefined : points[active]

  function follow(event: React.PointerEvent<SVGSVGElement>) {
    const box = event.currentTarget.getBoundingClientRect()
    const at = ((event.clientX - box.left) / box.width) * W
    setActive(points.reduce((best, _, i) => (Math.abs(x(i) - at) < Math.abs(x(best) - at) ? i : best), 0))
  }

  return (
    <section>
      <div className="row">
        <h2>Quality score over time</h2>
        <label className="right">
          File{' '}
          <select value={file} onChange={(e) => { setChosen(e.target.value); setActive(null) }}>
            {files.map((f) => <option key={f}>{f}</option>)}
          </select>
        </label>
      </div>
      {points.length < 2 ? (
        <p className="muted">Scan {file} again after changing it to see how its score moves.</p>
      ) : (
        <div className="chart">
          <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Quality score of ${file} over ${points.length} scans. The table below has every value.`}
            onPointerMove={follow} onPointerLeave={() => setActive(null)} onClick={() => hovered && navigate(`/scans/${hovered.id}`)}>
            {[0, 50, 100].map((tick) => (
              <g key={tick}>
                <line x1={LEFT} x2={W - RIGHT} y1={y(tick)} y2={y(tick)} className="grid" />
                <text x={LEFT - 8} y={y(tick) + 4} textAnchor="end">{tick}</text>
              </g>
            ))}
            {active !== null && <line x1={x(active)} x2={x(active)} y1={TOP} y2={H - BOTTOM} className="crosshair" />}
            <polyline points={points.map((s, i) => `${x(i)},${y(s.score!)}`).join(' ')} className="line" />
            {points.map((s, i) => <circle key={s.id} cx={x(i)} cy={y(s.score!)} r={i === active ? 6 : 4.5} className="dot" />)}
            <text x={x(0)} y={H - 6}>{when(points[0])}</text>
            <text x={x(points.length - 1)} y={H - 6} textAnchor="end">{when(points[points.length - 1])}</text>
          </svg>
          {hovered && active !== null && (
            <div className="tip" style={{ left: `${(x(active) / W) * 100}%`, top: `${(y(hovered.score!) / H) * 100}%` }} data-side={active > points.length / 2 ? 'left' : 'right'}>
              <b>{hovered.score}/100</b><br />{when(hovered)}
            </div>
          )}
        </div>
      )}
    </section>
  )
}
