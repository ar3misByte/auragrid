import { useCallback, useEffect, useRef, useState } from 'react'

export type ZoneCfg = { id: string; name: string; type: string; x: number; y: number; w: number; h: number; cap: number; ac_kw: number; fans: number; node: boolean }
export type Site = { template: string; name: string; kind: string; w: number; h: number; tariff: number; open: number; close: number; weekend: boolean; climate: string
  co2_target: number; debounce_s: number; led_occupied: number; led_vacant: number; base_setpoint: number; zones: ZoneCfg[] }
export type Zone = { id: string; n: number; cap: number; t: number; rh: number; co2: number; fan: number; led: number; damper: number; vent: number; set: number; heat: number
  w: number[]; bw: number[]; hold: number; auto: boolean; src: string; fa: number[]; fb: number[] }
export type Fault = { id: string; kind: string; zone: string; room: string; title: string; part: string; unit: string; why: string; good: number; now: number; trend: number[]; kwh: number; rs: number }
export type By = Record<'Cooling' | 'Fans' | 'Lights', number>
export type Snap = {
  clock: string; day: string; hour: number; speed: number; open: boolean; site: Site; out: { t: number; rh: number }; comfort: number[]
  kw: number[]; people: number; cap: number; today: number[]; zones: Zone[]; series: number[][]; days: number[][]; split: Record<'ac' | 'light' | 'fan', number[]>
  event: null | { target: number; now: number[]; left: number; total: number; saved: number; by: By; trace: number[][]; source: string }
  last: null | { status: string; cut: number; target: number; saved: number; by: By; minutes: number }
  adr: { t: string; way: string; name: string; text: string }[]; adr_mode: string; faults: Fault[]
  log: { t: string; kind: string; zone: string | null; text: string }[]
  hw: null | { online: boolean; age: number; armed: boolean; co2_kind: string; rssi: number | null; fan_w: number | null }
}
export type Cmd = Record<string, unknown> & { cmd: string }
export type Live = { snap: Snap | null; status: 'connecting' | 'live' | 'lost' | 'failed'; note: string; operator: boolean; send: (c: Cmd) => void; dismiss: () => void; preview: boolean }

export const PREVIEW = import.meta.env.MODE === 'preview'

export function useLive(): Live {
  const [snap, setSnap] = useState<Snap | null>(null)
  const [status, setStatus] = useState<Live['status']>('connecting')
  const [note, setNote] = useState('')
  const [operator, setOperator] = useState(false)
  const out = useRef<(c: Cmd) => void>(() => {})
  const take = useCallback((d: Record<string, unknown>) => {
    if ('clock' in d) setSnap(d as unknown as Snap)
    if (typeof d.operator === 'boolean') setOperator(d.operator)
    if (typeof d.error === 'string') setNote(d.error)
  }, [])

  useEffect(() => {
    let stop = false
    let cleanup = () => {}
    if (PREVIEW) {
      import('./preview').then(m => m.start(take, s => !stop && setStatus(s))).then(p => { if (stop) p.close(); else { out.current = p.send; cleanup = p.close } }).catch(e => { console.error(e); setStatus('failed') })
    } else {
      let ws: WebSocket, wait = 1000, timer = 0
      const open = () => {
        ws = new WebSocket(`${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}/ws`)
        ws.onopen = () => { wait = 1000; setStatus('live') }
        ws.onmessage = e => take(JSON.parse(e.data))
        ws.onclose = () => { if (stop) return; setOperator(false); setStatus(s => (s === 'connecting' ? s : 'lost')); timer = window.setTimeout(open, wait); wait = Math.min(wait * 1.6, 10000) }
      }
      open()
      const ping = window.setInterval(() => ws.readyState === 1 && ws.send('{"cmd":"ping"}'), 60000)
      out.current = c => (ws.readyState === 1 ? ws.send(JSON.stringify(c)) : setNote('Not connected. Try again in a moment.'))
      cleanup = () => { clearTimeout(timer); clearInterval(ping); ws.close() }
    }
    return () => { stop = true; cleanup() }
  }, [take])
  const send = useCallback((c: Cmd) => out.current(c), [])
  const dismiss = useCallback(() => setNote(''), [])
  return { snap, status, note, operator, send, dismiss, preview: PREVIEW }
}

export const inr = (v: number) => '₹' + Math.round(v).toLocaleString('en-IN')
export const pct = (base: number, now: number) => (base > 0.001 ? Math.round(100 * (1 - now / base)) : 0)
export const sum = (a: number[]) => a.reduce((x, y) => x + y, 0)
