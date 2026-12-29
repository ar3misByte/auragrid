import { useEffect, useRef, useState } from 'react'

export function useWidth<T extends Element>() {
  const ref = useRef<T>(null), [w, set] = useState(0)
  useEffect(() => { const ro = new ResizeObserver(e => set(Math.round(e[0].contentRect.width))); if (ref.current) ro.observe(ref.current); return () => ro.disconnect() }, [])
  return [ref, w] as const
}
export type Line = { name: string; color: string; d: number[][]; dash?: boolean; at?: number; dy?: number }
type Props = { h: number; x: [number, number]; y: [number, number]; yt: number[]; xt: [number, string][]; lines: Line[]; band?: [number, number, string]; between?: boolean; fmt: (v: number) => string; xf: (v: number) => string; now?: number; label: string }

export function Lines({ h, x, y, yt, xt, lines, band, between, fmt, xf, now, label }: Props) {
  const [ref, W] = useWidth<HTMLDivElement>(), [at, setAt] = useState<number | null>(null)
  const l = 34, r = 14, t = 14, b = 26
  const X = (v: number) => l + ((v - x[0]) / (x[1] - x[0])) * (W - l - r), Y = (v: number) => h - b - ((v - y[0]) / (y[1] - y[0])) * (h - t - b)
  const path = (d: number[][]) => 'M' + d.map(p => X(p[0]).toFixed(1) + ' ' + Y(p[1]).toFixed(1)).join('L')
  const near = (d: number[][], v: number) => d.reduce((a, p) => (Math.abs(p[0] - v) < Math.abs(a[0] - v) ? p : a), d[0])
  const hit = at === null ? null : lines.filter(q => q.d.length).map(q => ({ q, p: near(q.d, at) })).filter(o => Math.abs(o.p[0] - at) < (x[1] - x[0]) / 12)
  return <div className="chart" ref={ref} style={{ height: h }} onPointerMove={e => { const q = e.currentTarget.getBoundingClientRect(); setAt(x[0] + ((e.clientX - q.left - l) / (W - l - r)) * (x[1] - x[0])) }} onPointerLeave={() => setAt(null)}>
    {W > 0 && <svg width={W} height={h} role="img" aria-label={label}>
      {band && <><rect x={l} y={Y(band[1])} width={W - l - r} height={Y(band[0]) - Y(band[1])} fill="#eaf8ed" /><text x={l + 8} y={Y(band[0]) - 8} className="ax">{band[2]}</text></>}
      {yt.map(v => <g key={v}><path d={`M${l} ${Y(v)}H${W - r}`} stroke="#e3e9e5" /><text x={l - 7} y={Y(v) + 4} textAnchor="end" className="ax">{v}</text></g>)}
      {xt.map(([v, n]) => <text key={v} x={X(v)} y={h - 6} textAnchor="middle" className="ax">{n}</text>)}
      {now !== undefined && <path d={`M${X(now)} ${t}V${h - b}`} stroke="#9db0a4" strokeDasharray="3 4" />}
      {between && lines[0].d.length > 1 && <path d={path(lines[0].d) + 'L' + [...lines[1].d].reverse().map(p => X(p[0]) + ' ' + Y(p[1])).join('L') + 'Z'} fill="#3dcd58" opacity=".18" />}
      {lines.map(q => q.d.length > 1 && <path key={q.name} d={path(q.d)} fill="none" stroke={q.color} strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" strokeDasharray={q.dash ? '6 6' : undefined} />)}
      {lines.map(q => { if (q.d.length < 2) return null; const p = q.at === undefined ? q.d[q.d.length - 1] : near(q.d, q.at); return <text key={q.name} x={X(p[0])} y={Y(p[1]) + (q.dy ?? -10)} textAnchor={X(p[0]) > W - 130 ? 'end' : X(p[0]) < 120 ? 'start' : 'middle'} className="nm">{q.name}</text> })}
      {hit?.map(o => <circle key={o.q.name} cx={X(o.p[0])} cy={Y(o.p[1])} r="5" fill={o.q.color} stroke="#fff" strokeWidth="2" />)}
    </svg>}
    {hit && hit.length > 0 && <div className="tip" style={{ left: Math.min(Math.max(X(hit[0].p[0]), 75), W - 75) }}><b>{xf(hit[0].p[0])}</b>{hit.map(o => <span key={o.q.name}><i style={{ background: o.q.color }} />{o.q.name} {fmt(o.p[1])}</span>)}</div>}
  </div>
}

export function DayBars({ days, today }: { days: number[][]; today: number[] }) {
  const all = [...days, today], max = Math.max(1, ...all.map(d => d[0])), [at, setAt] = useState<number | null>(null)
  const n = at ?? all.length - 1, d = all[n], left = all.length - 1 - n
  return <div className="days"><p className="daysay"><b>{left === 0 ? 'Today so far' : left === 1 ? 'Yesterday' : `${left} days ago`}</b> {d[0] < 0.5 ? 'Building closed' : `${d[1].toFixed(0)} kWh used, ${(d[0] - d[1]).toFixed(0)} kWh saved`}</p>
    <div className="bars" onPointerLeave={() => setAt(null)}>{all.map((q, i) => <div key={i} className={i === n ? 'on' : ''} onPointerEnter={() => setAt(i)} onPointerDown={() => setAt(i)}><i style={{ height: `${(q[0] / max) * 100}%` }}><b style={{ height: `${q[0] ? (q[1] / q[0]) * 100 : 0}%` }} /></i></div>)}</div>
    <div className="ends"><span>30 days ago</span><span>Today</span></div></div>
}

export function Ring({ value, max, big, small, color = '#0a9a45', size = 132, mark }: { value: number; max: number; big: string; small: string; color?: string; size?: number; mark?: number }) {
  const r = 52, a = 270, len = (2 * Math.PI * r * a) / 360, k = Math.min(1, Math.max(0, value / max)), m = mark === undefined ? null : ((135 + (a * mark) / max) * Math.PI) / 180
  return <svg className="ring" width={size} height={size} viewBox="0 0 128 128" role="img" aria-label={`${small}: ${big}`}><g fill="none" strokeWidth="11" strokeLinecap="round" transform="rotate(135 64 64)"><circle cx="64" cy="64" r={r} stroke="#e6ece8" strokeDasharray={`${len} 999`} />{k > 0.005 && <circle className="arc" cx="64" cy="64" r={r} stroke={color} strokeDasharray={`${len * k} 999`} />}</g>
    {m !== null && <path d={`M${64 + 43 * Math.cos(m)} ${64 + 43 * Math.sin(m)}L${64 + 61 * Math.cos(m)} ${64 + 61 * Math.sin(m)}`} stroke="#0b3d24" strokeWidth="3" />}
    <text x="64" y="70" textAnchor="middle" fontSize="25" fontWeight="600" fill="#12291c">{big}</text><text x="64" y={size > 160 ? 113 : 122} textAnchor="middle" fontSize={size > 160 ? 9.5 : 14} fill="#52655a">{small}</text></svg>
}
