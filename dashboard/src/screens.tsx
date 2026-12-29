import { useState } from 'react'
import { ArrowLeft, ArrowRight, Building2, Check, Download, Fan as FanI, Lightbulb, Snowflake, UtilityPole, Wind, Zap } from 'lucide-react'
import { DayBars, Lines, Ring } from './charts'
import { Iso, LAYERS, MiniPlan, type Layer } from './Iso'
import { inr, pct, PREVIEW, sum, type By, type Live, type Snap } from './live'

export type P = { s: Snap; live: Live; go: (h: string) => void }
const hh = (v: number) => `${Math.floor(v)}:${String(Math.floor((v % 1) * 60 + 0.01)).padStart(2, '0')}`

export function Overview({ s, go }: P) {
  const [layer, setLayer] = useState<Layer>('people')
  const save = pct(s.kw[0], s.kw[1]), top = s.faults[0], x0 = s.site.kind === 'home' ? 0 : Math.max(0, s.site.open - 1), x1 = s.site.kind === 'home' ? 24 : Math.min(24, s.site.close + 1)
  const ser = s.series.filter(p => p[0] >= x0), ym = Math.max(2, Math.ceil(Math.max(...ser.map(p => p[0 + 1]), 1) / 4) * 4), L = LAYERS[layer]
  return <div className="over">
    <section className="stage"><div className="stagehead"><div className="seg" role="group" aria-label="Colour rooms by">{(Object.keys(LAYERS) as Layer[]).map(k => <button key={k} aria-pressed={k === layer} onClick={() => setLayer(k)}>{LAYERS[k].label}</button>)}</div>
      <div className="scale"><span>{L.low}</span><i style={{ background: `linear-gradient(90deg,${L.stops.join(',')})` }} /><span>{L.high}</span></div></div>
      <Iso s={s} layer={layer} pick={id => go('room-' + id)} /></section>
    <aside className="side">
      <div className="hero"><span>Power right now</span><strong>{s.kw[1].toFixed(1)}<small> kW</small></strong>
        <div className="vs"><i style={{ width: `${Math.min(100, (s.kw[1] / Math.max(s.kw[0], s.kw[1], 0.01)) * 100)}%` }} /></div><p>{save >= 0 ? <><b>{save}% less</b> than the same building without AuraGrid</> : <>Above the usual level for now</>}</p></div>
      <div className="two"><div><strong>{s.people}</strong><span>people inside</span></div><div><strong>{inr((s.today[0] - s.today[1]) * s.site.tariff)}</strong><span>saved today</span></div></div>
      {top ? <button className={top.rs < 10 ? 'alert low' : 'alert'} onClick={() => go('faults')}><span><b>{top.title}</b>{top.room}, costing {inr(top.rs)} a day{s.faults.length > 1 ? `, and ${s.faults.length - 1} more` : ''}</span><ArrowRight size={18} /></button> : <div className="alert fine"><Check size={18} /><span><b>No open faults</b>All equipment behaves as expected</span></div>}
      <div className="day"><h3>Today <span>kW</span></h3><Lines h={230} label="Power today, usual against AuraGrid" x={[x0, x1]} y={[0, ym]} yt={[0, ym / 2, ym]} xt={[x0 + 1, Math.round((x0 + x1) / 2), x1 - 1].map(v => [v, v + ':00'])} between now={s.hour} fmt={v => v.toFixed(1) + ' kW'} xf={hh}
        lines={[{ name: 'Without', color: '#7d8a82', d: ser.map(p => [p[0], p[1]]), at: x0 + 2.6 }, { name: 'AuraGrid', color: '#0a9a45', d: ser.map(p => [p[0], p[2]]), at: x0 + 2.6, dy: 22 }]} /></div>
    </aside></div>
}

export function Room({ s, go, id }: P & { id: string }) {
  const c = s.site.zones.find(z => z.id === id), z = s.zones.find(q => q.id === id)
  if (!c || !z) return <div className="empty"><h2>That room is not in this building</h2><button className="btn" onClick={() => go('overview')}>Back to the floor</button></div>
  const f = z.fa.map((v, i) => [i * 3, v]), g = z.fb.map((v, i) => [i * 3, v]), lo = Math.floor(Math.min(...z.fa, ...z.fb, s.comfort[0])), hi = Math.ceil(Math.max(...z.fa, ...z.fb, s.comfort[2])), rise = g[10][1] - f[10][1]
  const log = s.log.filter(l => l.zone === id).slice(-4).reverse(), i = s.site.zones.indexOf(c), step = (d: number) => go('room-' + s.site.zones[(i + d + s.site.zones.length) % s.site.zones.length].id)
  const real = z.src === 'hardware', yt = Array.from({ length: hi - lo + 1 }, (_, k) => lo + k)
  return <div className="room1"><div className="crumb"><button className="link" onClick={() => go('overview')}><ArrowLeft size={18} />Floor</button><h2>{c.name}</h2><span className={'tag' + (real ? ' real' : '')}>{real ? 'Real sensor node' : 'Simulated'}</span><div className="grow" /><button className="ib" aria-label="Previous room" onClick={() => step(-1)}><ArrowLeft size={18} /></button><button className="ib" aria-label="Next room" onClick={() => step(1)}><ArrowRight size={18} /></button></div>
    <div className="roomgrid"><section className="stage small"><Iso s={s} layer="people" only={id} /><p className="cap">{z.n ? <><b>{z.n} of {c.cap} people</b>, giving off {(z.heat / 1000).toFixed(1)} kW of heat</> : <b>Empty</b>}{z.hold > 0 && <span className="hold">Fan waits {z.hold} s</span>}</p></section>
      <section className="rings"><Ring value={z.t - 18} max={16} big={z.t.toFixed(1) + '°'} small="Temperature" color={z.t > s.comfort[2] + 0.2 && z.n ? '#d9621a' : '#0a9a45'} /><Ring value={z.co2 - 400} max={1200} mark={s.site.co2_target - 400} big={String(z.co2)} small={real && s.hw?.co2_kind === 'estimate' ? 'Air, estimated' : 'CO₂, ppm'} color={z.co2 > s.site.co2_target + 100 ? '#d9621a' : '#1f86c9'} />
        <ul className="act"><li><FanI size={20} className={z.fan ? 'turn' : ''} style={z.fan ? { animationDuration: `${2.6 - z.fan / 50}s` } : undefined} /><span>Fan</span><i><b style={{ width: z.fan + '%' }} /></i><em>{z.fan}%</em></li><li><Lightbulb size={20} /><span>Lights</span><i><b style={{ width: z.led + '%' }} /></i><em>{z.led}%</em></li><li><Wind size={20} /><span>Fresh air</span><i><b style={{ width: z.damper / 0.9 + '%' }} /></i><em>{z.damper}°</em></li><li><Snowflake size={20} /><span>Cooling</span><i><b style={{ width: Math.min(100, z.w[0] / (c.ac_kw * 3)) + '%' }} /></i><em>{(z.w[0] / 1000).toFixed(1)} kW</em></li></ul></section>
      <section className="panel"><h3>Next 30 minutes <span>°C</span></h3><Lines h={230} label="Temperature forecast" x={[0, 30]} y={[lo, hi]} yt={yt.length > 7 ? yt.filter((_, k) => k % 2 === 0) : yt} xt={[[0, 'Now'], [10, '10'], [20, '20'], [29, '30 min']]} band={[s.comfort[0], s.comfort[2], 'Comfort band']} fmt={v => v.toFixed(1) + '°'} xf={v => (v ? `In ${v} min` : 'Now')}
        lines={rise > 0.12 ? [{ name: 'Ignoring headcount', color: '#7d8a82', d: g, dash: true, at: 21 }, { name: 'AuraGrid', color: '#0a9a45', d: f, at: 21, dy: 20 }] : [{ name: 'AuraGrid', color: '#0a9a45', d: f, at: 21 }]} /></section>
      <section className="panel"><h3>What it just did</h3>{log.length ? <ol className="log">{log.map((l, k) => <li key={l.t + k}><time>{l.t}</time>{l.text}</li>)}</ol> : <p className="mute">Nothing has changed in the last few minutes.</p>}</section></div></div>
}

const WHAT: [keyof By, string, typeof Zap][] = [['Cooling', 'Cooling eased', Snowflake], ['Fans', 'Fans slowed', FanI], ['Lights', 'Lights dimmed', Lightbulb]]
const left = (v: number) => `${Math.floor(v / 60)}:${String(v % 60).padStart(2, '0')}`

export function Grid({ s, live }: P) {
  const [t, setT] = useState(10), [m, setM] = useState(15), [sent, setSent] = useState(0)
  const ev = s.event, cut = ev ? 100 * (1 - ev.now[1] / Math.max(ev.now[0], 0.01)) : s.last?.cut ?? 0, by = ev?.by ?? s.last?.by, tot = by ? Math.max(0.0001, ...Object.values(by)) : 1
  const wait = !ev && Date.now() - sent < 4000
  const tr = ev?.trace ?? [], ys = tr.flat(), lo = Math.floor(Math.min(...ys, 1e9) * 0.92), hi = Math.ceil(Math.max(...ys, 1) * 1.04)
  return <div className="grid1"><section className={'flow' + (ev ? ' on' : '')}><div><UtilityPole size={34} /><b>Utility</b><span>{ev ? `Asks for ${ev.target}%` : wait ? 'Sending request' : 'No request'}</span></div><i /><div><Zap size={34} /><b>Gateway</b><span>{ev ? 'Opted in' : 'Listening'}</span></div><i /><div><Building2 size={34} /><b>{s.site.zones.length} rooms</b><span>{ev ? 'Easing back' : 'Running normally'}</span></div></section>
    <div className="gridrow"><section className="panel mid">{ev || s.last ? <><Ring size={210} value={cut} max={20} mark={ev?.target ?? s.last?.target} big={cut.toFixed(1) + '%'} small={ev ? 'cut right now' : 'cut last time'} />
      <p className="say">{ev ? <><b>{left(ev.left)} left.</b> {ev.saved.toFixed(2)} kWh avoided so far.</> : <><b>{s.last!.saved} kWh avoided</b> in {s.last!.minutes} min, {s.last!.status}.</>}</p></> : <><Ring size={210} value={0} max={20} mark={t} big="0%" small="no event yet" /><p className="say">The notch marks the cut you ask for.</p></>}
      {ev ? <button className="btn quiet" onClick={() => live.send({ cmd: 'event_cancel' })}>End event now</button> : <div className="ask"><div className="seg" role="group" aria-label="Cut">{[5, 10, 15].map(v => <button key={v} aria-pressed={v === t} onClick={() => setT(v)}>{v}%</button>)}</div><div className="seg" role="group" aria-label="Length">{[15, 30, 60].map(v => <button key={v} aria-pressed={v === m} onClick={() => setM(v)}>{v} min</button>)}</div><button className="btn" disabled={wait} onClick={() => { setSent(Date.now()); live.send({ cmd: 'event', target: t, minutes: m }) }}>{wait ? 'Waiting for the gateway' : 'Send peak event'}</button></div>}</section>
      <section className="panel"><h3>{ev ? 'Without the event, and now' : 'What gave way'} <span>{ev ? 'kW' : 'kWh avoided'}</span></h3>
        {ev && tr.length > 1 && <Lines h={190} label="Power during the event" x={[0, Math.max(20, tr.length - 1)]} y={[lo, hi]} yt={[lo, hi]} xt={[]} between fmt={v => v.toFixed(2) + ' kW'} xf={v => `Update ${v + 1}`} lines={[{ name: 'Without', color: '#7d8a82', d: tr.map((p, i) => [i, p[0]]) }, { name: 'Now', color: '#0a9a45', d: tr.map((p, i) => [i, p[1]]), dy: 20 }]} />}
        {by ? <ul className="gave">{WHAT.map(([k, n, I]) => <li key={k}><I size={20} /><span>{n}</span><i><b style={{ width: `${Math.max(0, by[k] / tot) * 100}%` }} /></i><em>{Math.max(0, by[k]).toFixed(2)}</em></li>)}</ul> : <p className="mute">Send an event to see which loads give way. Occupied rooms stay in the comfort band and fresh air never drops below code.</p>}</section>
      <section className="panel"><h3>Messages <span>{s.adr_mode}</span></h3>{s.adr.length ? <ol className="log adr">{[...s.adr].reverse().slice(0, 6).map((a, i) => <li key={a.t + a.name + i}><time>{a.t}</time><div>{a.text}<code>{a.name}</code></div></li>)}</ol> : <p className="mute">{PREVIEW ? 'This preview skips the OpenADR messages. The hosted version sends real ones and lists them here.' : 'Messages appear when an event is sent.'}</p>}</section></div></div>
}

export function Faults({ s, live }: P) {
  const [sel, setSel] = useState<string | null>(null), f = s.faults.find(q => q.id === sel) ?? s.faults[0]
  if (!f) return <div className="empty"><Check size={44} /><h2>No open faults</h2><p>Diagnostics compare cooling, air flow and fan power with what each room should need. Use Demo to simulate one.</p></div>
  const max = s.faults[0].rs || 1, tot = sum(s.faults.map(q => q.rs)), d = f.trend.map((v, i) => [i - 13, v]), top = Math.max(f.good, ...f.trend) * 1.15, unit = f.unit === 'COP' ? 'COP' : f.unit
  const fmt = (v: number) => (f.unit === 'COP' ? v.toFixed(1) : String(Math.round(v)))
  return <div className="faults"><section className="panel"><h3 className="big">{inr(tot)} a day is leaking away</h3><ul className="rank">{s.faults.map(q => <li key={q.id}><button aria-pressed={q.id === f.id} onClick={() => setSel(q.id)}><span><b>{q.title}</b>{q.room}</span><i><b style={{ width: `${(q.rs / max) * 100}%` }} /></i><em>{inr(q.rs)}</em></button></li>)}</ul></section>
    <section className="panel"><div className="fh"><div><h3 className="big">{f.title}</h3><p>{f.why}.</p></div><MiniPlan zones={s.site.zones} w={s.site.w} h={s.site.h} mark={f.zone} /></div>
      <h3>{unit} <span>last 14 days, simulated</span></h3><Lines h={230} label={`${f.unit} over 14 days`} x={[-13, 0]} y={[0, top]} yt={[0, +(f.good).toPrecision(2)]} xt={[[-13, '13 days ago'], [-6, '6 days ago'], [-0.6, 'Today']]} fmt={fmt} xf={v => (v ? `${-v} days ago` : 'Today')} lines={[{ name: `Expected ${fmt(f.good)}`, color: '#7d8a82', d: [[-13, f.good], [0, f.good]], dash: true, at: -13, dy: f.now > f.good ? 20 : -10 }, { name: `Measured ${fmt(f.now)}`, color: '#c5362b', d, dy: f.now > f.good ? -10 : 22 }]} />
      <div className="fend"><div><strong>{f.kwh}</strong><span>kWh wasted a day</span></div><div><strong>{inr(f.rs * 30)}</strong><span>a month if ignored</span></div><button className="btn" onClick={() => live.send({ cmd: 'fix', id: f.id })}>Mark fixed</button></div></section></div>
}

export function Savings({ s }: P) {
  const b = sum(s.days.map(d => d[0])) + s.today[0], a = sum(s.days.map(d => d[1])) + s.today[1], rows: [string, number[], typeof Zap][] = [['Cooling', s.split.ac, Snowflake], ['Lights', s.split.light, Lightbulb], ['Fans', s.split.fan, FanI]], max = Math.max(...rows.map(r => r[1][0]), 1)
  const csv = PREVIEW ? null : '/export.csv'
  return <div className="savings"><section className="panel sum"><div><strong>{inr((b - a) * s.site.tariff)}</strong><span>saved in 30 days at ₹{s.site.tariff} a unit</span></div><div><strong>{pct(b, a)}%</strong><span>less electricity</span></div><div><strong>{Math.round((b - a) * 0.71).toLocaleString('en-IN')} kg</strong><span>less CO₂, at about 0.71 kg a unit</span></div>{csv && <a className="btn quiet" href={csv}><Download size={18} />CSV</a>}</section>
    <section className="panel"><h3>Every day, usual use against AuraGrid</h3><DayBars days={s.days} today={s.today} /></section>
    <section className="panel"><h3>Where it comes from <span>30 days, kWh</span></h3><ul className="where">{rows.map(([n, v, I]) => <li key={n}><I size={22} /><span>{n}</span><div><i style={{ width: `${(v[0] / max) * 100}%` }}><b style={{ width: `${(v[1] / Math.max(v[0], 0.1)) * 100}%` }} /></i><small>{Math.round(v[1]).toLocaleString('en-IN')} of {Math.round(v[0]).toLocaleString('en-IN')}</small></div><em>−{pct(v[0], v[1])}%</em></li>)}</ul>
      <p className="mute">Simulated result, not a meter reading. “Usual” means cooling at {s.site.base_setpoint}°, with fans and lights fully on during opening hours. You can change that in Setup.</p></section></div>
}
