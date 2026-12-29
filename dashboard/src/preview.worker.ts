// Preview build only: runs the server's own engine.py inside the page through MicroPython,
// so there is one simulator and nothing has to be downloaded. It runs in a worker to keep the page smooth.
import { loadMicroPython } from '../node_modules/@micropython/micropython-webassembly-pyscript/micropython.mjs'
import wasm from 'virtual:micropython-wasm'
import engine from '../../backend-simulator/auragrid/engine.py?raw'
import sites from '../../backend-simulator/auragrid/sites.py?raw'
import type { Cmd } from './live'

async function boot() {
  const bytes = Uint8Array.from(atob(wasm), c => c.charCodeAt(0))
  const url = URL.createObjectURL(new Blob([bytes], { type: 'application/wasm' }))
  const mp = await loadMicroPython({ url, heapsize: 16 * 1024 * 1024 })
  URL.revokeObjectURL(url)
  mp.FS.mkdir('/auragrid')
  mp.FS.writeFile('/auragrid/__init__.py', '')
  mp.FS.writeFile('/auragrid/engine.py', engine)
  mp.FS.writeFile('/auragrid/sites.py', sites)
  mp.runPython(`
import json, sys
sys.path.insert(0, '/')
from auragrid.engine import Engine
E = Engine()
E.adr_mode = 'Not in this preview'
def call(s):
    c = json.loads(s)
    err = E.tick(1.0) if c['cmd'] == 'tick' else E.command(c)
    d = E.snapshot()
    if err:
        d['error'] = err
    return json.dumps(d)
`)
  const call = mp.globals.get('call') as (s: string) => string
  const run = (c: Cmd) => postMessage(call(JSON.stringify(c)))
  run({ cmd: 'tick' })
  setInterval(() => run({ cmd: 'tick' }), 1000)
  onmessage = e => run(e.data)
}
boot().catch(e => { setTimeout(() => { throw e }) })
