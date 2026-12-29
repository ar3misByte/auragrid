/// <reference types="vite/client" />
declare module '*/micropython.mjs' {
  export function loadMicroPython(o: { url: string; heapsize: number }): Promise<{ FS: { mkdir(p: string): void; writeFile(p: string, d: string): void }; runPython(s: string): unknown; globals: { get(n: string): unknown } }>
}
declare module 'virtual:micropython-wasm' { const s: string; export default s }
