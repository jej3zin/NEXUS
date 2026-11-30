// Audio samples only invalidate subscribers to the spectrum, not the desktop shell.
let bands: readonly number[] = [];
const listeners = new Set<() => void>();
export function publishSpectrum(next: readonly number[]) {
 if (next.length === bands.length && next.every((x,i)=>Math.abs(x-bands[i])<.015)) return;
 bands = next;
 for (const listener of listeners) listener();
}
export function subscribeSpectrum(listener:()=>void) { listeners.add(listener); return ()=>{listeners.delete(listener);}; }
export function readSpectrum() { return bands; }
