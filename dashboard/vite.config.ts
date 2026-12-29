import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import { viteSingleFile } from 'vite-plugin-singlefile'
import { readFileSync } from 'node:fs'

// `npm run build` makes the site the server hosts. `npm run build:preview` makes one HTML file
// that runs the Python simulator inside the browser, for sharing without a server.
const wasm = () => ({
  name: 'micropython-wasm',
  resolveId: (id: string) => (id === 'virtual:micropython-wasm' ? '\0mpwasm' : undefined),
  load: (id: string) => (id === '\0mpwasm' ? `export default ${JSON.stringify(readFileSync(new URL('./node_modules/@micropython/micropython-webassembly-pyscript/micropython.wasm', import.meta.url)).toString('base64'))}` : undefined),
})

export default defineConfig(({ mode }) => ({
  plugins: [react(), wasm(), ...(mode === 'preview' ? [viteSingleFile()] : [])],
  worker: { format: 'es' as const, plugins: () => [wasm()], rolldownOptions: { output: { codeSplitting: false } } },
  build: { outDir: mode === 'preview' ? 'preview' : 'dist' },
  server: { proxy: { '/ws': { target: 'ws://localhost:8000', ws: true }, '/export.csv': 'http://localhost:8000' }, fs: { allow: ['..'] } },
}))
