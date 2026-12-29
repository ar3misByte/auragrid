import Sim from './preview.worker?worker&inline'
import type { Cmd } from './live'

export function start(take: (d: Record<string, unknown>) => void, status: (s: 'live') => void) {
  return new Promise<{ close: () => void; send: (c: Cmd) => void }>((ok, no) => {
    const w = new Sim()
    let up = false
    w.onerror = e => { console.error(e.message); if (!up) no(new Error(e.message)) }
    w.onmessage = e => {
      take(JSON.parse(e.data))
      if (up) return
      up = true
      status('live')
      ok({ close: () => w.terminate(), send: c => (c.cmd === 'unlock' || c.cmd === 'arm' ? take({ error: 'Real hardware needs the hosted version.' }) : w.postMessage(c)) })
    }
  })
}
