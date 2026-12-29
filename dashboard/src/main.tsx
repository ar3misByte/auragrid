import { StrictMode, useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { IndianRupee, LayoutDashboard, Minus, Play, Plus, Settings, TriangleAlert, UtilityPole, X } from 'lucide-react'
import '@fontsource/ibm-plex-sans/latin-400.css'
import '@fontsource/ibm-plex-sans/latin-500.css'
import '@fontsource/ibm-plex-sans/latin-600.css'
import '@fontsource/ibm-plex-sans/latin-ext-400.css'
import '@fontsource/ibm-plex-sans/latin-ext-600.css'
import './style.css'
import { useLive, type Live, type Snap } from './live'
import { Faults, Grid, Overview, Room, Savings } from './screens'
import { Setup } from './Setup'

const NAV: [string, string, typeof Play][] = [['overview', 'Overview', LayoutDashboard], ['grid', 'Grid events', UtilityPole], ['faults', 'Faults', TriangleAlert], ['savings', 'Savings', IndianRupee], ['setup', 'Setup', Settings]]
const KINDS: [string, string][] = [['leak', 'Refrigerant leak'], ['cop', 'Dirty condenser'], ['damper', 'Stuck damper'], ['fan', 'Failing fan']]
const page = () => location.hash.slice(1) || 'overview'

function Logo() { return <svg width="30" height="30" viewBox="0 0 30 30" aria-hidden="true"><rect width="30" height="30" rx="7" fill="#007a33" /><path d="M7 22L15 7l8 15" fill="none" stroke="#fff" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round" /><circle cx="15" cy="19" r="2.6" fill="#3dcd58" /></svg> }

function Demo({ s, live, close, at }: { s: Snap; live: Live; close: () => void; at: string }) {
  const here = at.startsWith('room-') ? at.slice(5) : null, first = s.site.zones.find(z => z.type === 'office' || z.type === 'retail' || z.type === 'living') ?? s.site.zones[0], [zone, setZone] = useState(here ?? first.id)
  useEffect(() => { if (here) setZone(here) }, [here])
  const send = live.send, target = s.site.zones.some(z => z.id === zone) ? zone : first.id
  return <aside className="demo" aria-label="Demo controls"><header><b>Demo controls</b><button className="ib" aria-label="Close" onClick={close}><X size={18} /></button></header>
    <h4>People</h4><ul className="ppl">{s.site.zones.map(c => { const z = s.zones.find(q => q.id === c.id)!; return <li key={c.id}><span>{c.name}</span>{z.src === 'hardware' ? <em>Real count {z.n}</em> : <><button className="ib" aria-label={`Fewer people in ${c.name}`} disabled={!z.n} onClick={() => send({ cmd: 'people', zone: c.id, value: Math.max(0, z.n - 1) })}><Minus size={16} /></button><b>{z.n}</b><button className="ib" aria-label={`More people in ${c.name}`} onClick={() => send({ cmd: 'people', zone: c.id, value: z.n + 1 })}><Plus size={16} /></button><button className="auto" aria-pressed={z.auto} onClick={() => send({ cmd: 'people', zone: c.id, value: z.auto ? z.n : null })}>Auto</button></>}</li> })}</ul>
    <h4>Clock</h4><div className="seg" role="group" aria-label="Speed">{[1, 10, 60, 300].map(v => <button key={v} aria-pressed={s.speed === v} onClick={() => send({ cmd: 'speed', value: v })}>{v}×</button>)}</div><div className="seg" role="group" aria-label="Jump to">{[['Morning', 9], ['Midday', 13], ['Evening', 17.5]].map(([n, v]) => <button key={n} onClick={() => send({ cmd: 'time', value: v })}>{n}</button>)}</div>
    <h4>Climate</h4><div className="seg" role="group" aria-label="Climate">{[['warm-humid', 'Humid'], ['composite', 'Composite'], ['hot-dry', 'Hot-dry']].map(([k, n]) => <button key={k} aria-pressed={s.site.climate === k} onClick={() => send({ cmd: 'climate', value: k })}>{n}</button>)}</div>
    <h4>Utility</h4>{s.event ? <button className="btn quiet full" onClick={() => send({ cmd: 'event_cancel' })}>End peak event</button> : <button className="btn full" onClick={() => send({ cmd: 'event', target: 10, minutes: 15 })}>Send 10% peak event</button>}
    <h4><label htmlFor="fz">Break something in</label></h4><select id="fz" value={target} onChange={e => setZone(e.target.value)}>{s.site.zones.map(z => <option key={z.id} value={z.id}>{z.name}</option>)}</select><div className="kinds">{KINDS.map(([k, n]) => <button key={k} onClick={() => send({ cmd: 'inject', kind: k, zone: target })}>{n}</button>)}</div></aside>
}

function App() {
  const live = useLive(), { snap: s, status } = live, [at, setAt] = useState(page()), [demo, setDemo] = useState(false)
  useEffect(() => { const f = () => { setAt(page()); window.scrollTo(0, 0) }; addEventListener('hashchange', f); return () => removeEventListener('hashchange', f) }, [])
  useEffect(() => { if (!live.note) return; const t = setTimeout(live.dismiss, 5000); return () => clearTimeout(t) }, [live.note])
  const go = (h: string) => { location.hash = h; setAt(h) }
  if (!s) return <div className="boot"><Logo />{status === 'failed' ? <><h1>The preview could not start</h1><p>Your browser blocked the simulator from loading. Reload, or run the project locally.</p></> : <><h1>{live.preview ? 'Starting the building' : 'Waking the building'}</h1><p>{live.preview ? 'Loading the simulator into your browser. The first time takes a few seconds.' : 'On free hosting this can take about a minute.'}</p><i /></>}</div>
  const room = at.startsWith('room-'), p = { s, live, go }
  return <div className={'app' + (demo ? ' withdemo' : '')}><nav className="rail" aria-label="Main"><a className="brand" href="#overview"><Logo /><b>AuraGrid</b></a>{NAV.map(([k, n, I]) => <a key={k} href={'#' + k} aria-current={k === at || (room && k === 'overview') ? 'page' : undefined}><I size={21} /><span>{n}</span>{k === 'faults' && s.faults.length > 0 && <em>{s.faults.length}</em>}{k === 'grid' && s.event && <em className="g">Live</em>}</a>)}</nav>
    <div className="body"><header className="top"><h1>{s.site.name}</h1><span className="wx">{s.out.t}° outside</span><div className="grow" />{status === 'lost' ? <span className="st bad">Reconnecting</span> : <span className="st">{s.day} {s.clock}{s.speed > 1 ? `, ${s.speed}× speed` : ''}</span>}{s.hw?.online && <span className="tag real">Node online</span>}<button className="btn demo-b" aria-expanded={demo} onClick={() => setDemo(!demo)}><Play size={16} />Demo</button></header>
      <main>{room ? <Room {...p} id={at.slice(5)} /> : at === 'grid' ? <Grid {...p} /> : at === 'faults' ? <Faults {...p} /> : at === 'savings' ? <Savings {...p} /> : at === 'setup' ? <Setup {...p} /> : <Overview {...p} />}</main></div>
    {demo && <Demo s={s} live={live} close={() => setDemo(false)} at={at} />}{live.note && <div className="toast" role="alert">{live.note}</div>}</div>
}
createRoot(document.getElementById('root')!).render(<StrictMode><App /></StrictMode>)
