import { memo, useMemo } from 'react'
import type { Snap, Zone, ZoneCfg } from './live'

export type Layer = 'people' | 'temp' | 'air' | 'power'
const C = Math.cos(Math.PI / 6), S = 0.5, U = 30           // px per metre
const P = (x: number, y: number, z = 0): [number, number] => [(x - y) * C * U, ((x + y) * S - z) * U]
const pts = (a: [number, number][]) => a.map(p => p.map(v => v.toFixed(1)).join(',')).join(' ')
const mix = (a: string, b: string, k: number) => {
  const h = (s: string) => [1, 3, 5].map(i => parseInt(s.slice(i, i + 2), 16)), t = Math.min(1, Math.max(0, k)), A = h(a), B = h(b)
  return `rgb(${A.map((v, i) => Math.round(v + (B[i] - v) * t)).join(',')})`
}

export const LAYERS: Record<Layer, { label: string; low: string; high: string; stops: string[]; color: (z: Zone, c: ZoneCfg, s: Snap) => string; value: (z: Zone) => string }> = {
  people: { label: 'People', low: 'Empty', high: 'Full', stops: ['#eef1ef', '#d5f5dc', '#7fdf92'], color: z => (z.n ? mix('#d5f5dc', '#7fdf92', z.n / z.cap) : '#eef1ef'), value: z => (z.n ? String(z.n) : 'Empty') },
  temp: { label: 'Temperature', low: 'Cool', high: 'Warm', stops: ['#8fcdec', '#f3f5f2', '#f6b26b'], color: (z, _c, s) => { const d = (z.t - s.comfort[1]) / 2; return d < 0 ? mix('#f3f5f2', '#8fcdec', -d) : mix('#f3f5f2', '#f6b26b', d) }, value: z => z.t.toFixed(1) + '°' },
  air: { label: 'Air', low: 'Fresh', high: 'Stale', stops: ['#eaf5fb', '#a9d6ee', '#3f93c4'], color: z => mix('#eaf5fb', '#3f93c4', (z.co2 - 420) / 1000), value: z => z.co2 + ' ppm' },
  power: { label: 'Power', low: 'Low', high: 'High', stops: ['#f1f7ee', '#b9e59f', '#4ba32b'], color: (z, c) => mix('#f1f7ee', '#4ba32b', (z.w[0] + z.w[1] + z.w[2]) / (c.w * c.h) / 60), value: z => ((z.w[0] + z.w[1] + z.w[2]) / 1000).toFixed(1) + ' kW' },
}

function Box({ x, y, w, d, h, z = 0, top, left, right }: { x: number; y: number; w: number; d: number; h: number; z?: number; top: string; left: string; right: string }) {
  return <g>
    <polygon points={pts([P(x, y + d, z), P(x + w, y + d, z), P(x + w, y + d, z + h), P(x, y + d, z + h)])} fill={left} />
    <polygon points={pts([P(x + w, y, z), P(x + w, y + d, z), P(x + w, y + d, z + h), P(x + w, y, z + h)])} fill={right} />
    <polygon points={pts([P(x, y, z + h), P(x + w, y, z + h), P(x + w, y + d, z + h), P(x, y + d, z + h)])} fill={top} />
  </g>
}
const wood = { top: '#ffffff', left: '#dfe6e1', right: '#cbd5ce' }

const Furniture = memo(function Furniture({ c }: { c: ZoneCfg }) {
  const b: React.ReactNode[] = [], { x, y, w, h } = c
  const put = (k: string, a: number, e: number, bw: number, bd: number, bh = 0.72) => b.push(<Box key={k} x={x + a} y={y + e} w={bw} d={bd} h={bh} {...wood} />)
  if (c.type === 'office' || c.type === 'cabin') for (let i = 0, a = 1.1; a + 2.2 < w - 0.4; a += 3.3, i++) for (let e = 1.3; e + 1 < h - 0.6; e += 2.5) put(`${i}${e}`, a, e, 2.3, 0.95)
  else if (c.type === 'meeting' || c.type === 'living') put('t', w * 0.26, h * 0.34, w * 0.48, h * 0.32, c.type === 'living' ? 0.42 : 0.72)
  else if (c.type === 'training') for (let e = 1.7; e + 0.6 < h - 0.6; e += 1.5) put(`${e}`, 1.6, e, w - 3.2, 0.5)
  else if (c.type === 'reception') put('r', w * 0.42, h * 0.2, w * 0.34, 0.75, 1.05)
  else if (c.type === 'pantry') { put('c', 0.2, 0.2, w - 0.4, 0.65, 0.95); for (let a = 1; a + 1 < w - 0.4; a += 2.1) put(`${a}`, a, h * 0.55, 1.05, 1.05) }
  else if (c.type === 'retail') for (let a = 1.2; a + 0.8 < w - 0.8; a += 2.4) put(`${a}`, a, 1.4, 0.75, h - 3.1, 1.25)
  else if (c.type === 'bedroom') put('b', 0.35, 0.35, 1.9, 1.6, 0.5)
  else if (c.type === 'kitchen') put('k', 0.15, 0.15, w - 0.3, 0.6, 0.9)
  return <g className="furn">{b}</g>
})

function seats(c: ZoneCfg) {
  const out: [number, number][] = [], g = Math.max(0.85, Math.min(1.35, Math.sqrt((c.w - 1) * (c.h - 1) / Math.max(4, c.cap * 1.2))))
  for (let b = 0.8; b < c.h - 0.4; b += g) for (let a = 0.8 + ((out.length % 2) * g) / 5; a < c.w - 0.4; a += g) out.push([c.x + a, c.y + b])
  let s = [...c.id].reduce((v, k) => v * 31 + k.charCodeAt(0), 7)
  for (let i = out.length - 1; i > 0; i--) { s = (s * 1103515245 + 12345) & 0x7fffffff; const j = s % (i + 1);[out[i], out[j]] = [out[j], out[i]] }
  return out
}

function Person({ x, y }: { x: number; y: number }) {
  const [a, b] = P(x, y)
  return <g transform={`translate(${a.toFixed(1)} ${b.toFixed(1)})`}><g className="person">
    <ellipse rx="8" ry="4" fill="#0b3d2433" /><path d="M-6.5 -1V-15a6.5 6.5 0 0 1 13 0V-1a6.5 3.2 0 0 1-13 0z" fill="#007a33" /><path d="M1.5 -21a6.5 6.5 0 0 1 5 6V-1a6.5 3.2 0 0 1-5 3z" fill="#005a27" /><circle cy="-27" r="5.4" fill="#0b3d24" /></g></g>
}

function Fan({ x, y, speed, n }: { x: number; y: number; speed: number; n: number }) {
  const [a, b] = P(x, y, 2.5)
  return <g transform={`translate(${a} ${b})`} opacity={speed ? 1 : 0.35}>
    <g transform={`matrix(${C} ${S} ${-C} ${S} 0 0)`}><circle r="24" fill={speed ? '#3dcd5826' : 'none'} />
      <g className={speed ? 'spin' : ''} style={speed ? { animationDuration: `${(2.6 - (speed / 100) * 2).toFixed(2)}s`, animationDelay: `-${n * 0.3}s` } : undefined}>
        {[0, 120, 240].map(r => <path key={r} transform={`rotate(${r})`} d="M3 -3L23 -5.5Q26 0 23 4L3 3z" fill={speed ? '#00843d' : '#9aa59e'} />)}</g></g><circle r="3" fill="#0b3d24" /></g>
}

const H = 1.5
export function Iso({ s, layer, only, pick, faults = true }: { s: Snap; layer: Layer; only?: string; pick?: (id: string) => void; faults?: boolean }) {
  const site = s.site, cfg = useMemo(() => site.zones.filter(z => !only || z.id === only).sort((a, b) => a.x + a.y + (a.w + a.h) / 2 - (b.x + b.y + (b.w + b.h) / 2)), [JSON.stringify(site.zones), only])
  const f = only && cfg[0] ? { x: cfg[0].x - 0.4, y: cfg[0].y - 0.4, w: cfg[0].w + 0.8, h: cfg[0].h + 0.8 } : { x: -0.5, y: -0.5, w: site.w + 1, h: site.h + 1 }
  const L = P(f.x, f.y + f.h)[0] - 14, R = P(f.x + f.w, f.y)[0] + 14, T = P(f.x, f.y, only ? 3.4 : 2.9)[1], B = P(f.x + f.w, f.y + f.h, -0.7)[1] + 6
  const W = R - L, Hh = B - T
  const lay = LAYERS[layer]
  return <div className={'iso' + (only ? ' one' : '')} style={{ aspectRatio: `${W} / ${Hh}` }}>
    <svg viewBox={`${L} ${T} ${W} ${Hh}`} role="img" aria-label={only ? 'Live view of the room' : `Live floor of ${site.name}, ${s.people} people inside`}>
      <defs><radialGradient id="glow"><stop offset="0" stopColor="#ffe9a8" /><stop offset="1" stopColor="#ffe9a8" stopOpacity="0" /></radialGradient></defs>
      <polygon points={pts([P(f.x + 0.5, f.y + f.h + 0.5, -0.75), P(f.x + f.w + 0.5, f.y + f.h + 0.5, -0.75), P(f.x + f.w + 0.5, f.y + 0.5, -0.75)])} fill="#0b3d2418" />
      <Box x={f.x} y={f.y} w={f.w} d={f.h} h={0.45} z={-0.45} top="#f7f9f7" left="#cfd9d2" right="#b9c6bd" />
      {cfg.map(c => {
        const z = s.zones.find(q => q.id === c.id); if (!z) return null
        const x2 = c.x + c.w, y2 = c.y + c.h, col = lay.color(z, c, s), mid = P(c.x + c.w / 2, c.y + c.h / 2), bad = faults && s.faults.some(q => q.zone === c.id)
        const st = seats(c).slice(0, Math.min(z.n, 40)).sort((a, b) => a[0] + a[1] - b[0] - b[1]), nf = Math.min(4, c.fans, Math.max(1, Math.round(c.w * c.h / 26)))
        return <g key={c.id} className={'room' + (pick ? ' can' : '')} onClick={() => pick?.(c.id)}>
          <polygon className="floor" points={pts([P(c.x, c.y), P(x2, c.y), P(x2, y2), P(c.x, y2)])} style={{ fill: col }} />
          <g clipPath={`url(#c${c.id})`}><clipPath id={'c' + c.id}><polygon points={pts([P(c.x, c.y), P(x2, c.y), P(x2, y2), P(c.x, y2)])} /></clipPath>
            <ellipse className="glow" cx={mid[0]} cy={mid[1]} rx={(c.w + c.h) * 13} ry={(c.w + c.h) * 7.5} fill="url(#glow)" style={{ opacity: z.led > 20 ? (z.led / 100) * 0.75 : 0 }} /></g>
          <polygon points={pts([P(c.x, c.y), P(x2, c.y), P(x2, c.y, H), P(c.x, c.y, H)])} fill="#ffffffb8" stroke="#bccac0" />
          <polygon points={pts([P(c.x, c.y), P(c.x, y2), P(c.x, y2, H), P(c.x, c.y, H)])} fill="#e8eeead0" stroke="#bccac0" />
          <polyline points={pts([P(c.x, y2), P(x2, y2), P(x2, c.y)])} fill="none" stroke={c.node && z.src === 'hardware' ? '#007a33' : '#a9b8ae'} strokeWidth={c.node && z.src === 'hardware' ? 4 : 2} />
          <Furniture c={c} />
          {st.map(p => <Person key={p.join()} x={p[0]} y={p[1]} />)}
          {c.fans > 0 && [...Array(nf)].map((_, i) => <Fan key={i} n={i} speed={z.fan} x={c.x + (c.w * (i + 0.5)) / nf} y={c.y + c.h / 2} />)}
          {bad && !only && (() => { const [a, b] = P(x2 - 0.5, c.y + 0.5, 1.9); return <g transform={`translate(${a} ${b})`}><path d="M0 14L-6 4H6z" fill="#c5362b" /><circle r="11" cy="-4" fill="#c5362b" /><path d="M0 -10v7M0 0.5v1.4" stroke="#fff" strokeWidth="2.6" strokeLinecap="round" /></g> })()}
        </g>
      })}
    </svg>
    {!only && cfg.map(c => { const z = s.zones.find(q => q.id === c.id); if (!z) return null; const [a, b] = P(c.x + c.w * 0.5, c.y, 1.9)
      return <button key={c.id} className="chip" style={{ left: `${((a - L) / W) * 100}%`, top: `${((b - T) / Hh) * 100}%` }} onClick={() => pick?.(c.id)}><span>{c.name}</span><b>{lay.value(z)}</b></button> })}
  </div>
}

export function MiniPlan({ zones, w, h, mark }: { zones: ZoneCfg[]; w: number; h: number; mark?: string }) {
  return <svg className="mini" viewBox={`-.3 -.3 ${w + 0.6} ${h + 0.6}`} aria-hidden="true"><rect width={w} height={h} fill="#f3f6f4" stroke="#a9b8ae" strokeWidth={w / 130} />
    {zones.map(z => <rect key={z.id} x={z.x} y={z.y} width={z.w} height={z.h} fill={mark ? (z.id === mark ? '#c5362b' : '#fff') : z.node ? '#3dcd58' : '#d5f5dc'} stroke="#7d8f84" strokeWidth={w / 180} />)}</svg>
}
