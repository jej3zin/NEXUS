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

let voiceLevel=0;
const voiceListeners=new Set<()=>void>();
export function publishVoiceLevel(value:number){
 const next=Number.isFinite(value)?Math.min(1,Math.max(0,value)):0;
 if(next!==0&&Math.abs(next-voiceLevel)<.015)return;
 if(next===voiceLevel)return;
 voiceLevel=next;
 for(const listener of voiceListeners)listener();
}
export function readVoiceLevel(){return voiceLevel;}
export function subscribeVoiceLevel(listener:()=>void){voiceListeners.add(listener);return()=>{voiceListeners.delete(listener);};}

// Eight bass bands (20–250 Hz), 24 mid bands (250–4000 Hz), 16 high bands.
// Logarithmic spacing; frequency ranges depend on the actual sample rate and FFT.
export function frequencyBands(data:Uint8Array,sampleRate:number,fftSize:number):number[]{
 if(!data.length||!Number.isFinite(sampleRate)||sampleRate<=0||fftSize<=0)return [];
 const hz=sampleRate/fftSize;
 const groups=[[20,250,8],[250,4000,24],[4000,Math.min(16000,sampleRate/2),16]];
 const result:number[]=[];
 for(const [low,high,count] of groups){
  for(let i=0;i<count;i++){
   if(high<=low){result.push(0);continue;}
   const from=low*Math.pow(high/low,i/count),to=low*Math.pow(high/low,(i+1)/count);
   const start=Math.max(1,Math.ceil(from/hz)),end=Math.min(data.length,Math.ceil(to/hz));
   let peak=0;
   for(let j=start;j<end;j++)peak=Math.max(peak,data[j]);
   result.push(peak/255);
  }
 }
 return result;
}
