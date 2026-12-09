export type Activity = "active" | "listening" | "speaking" | "thinking" | "researching" | "music";
export const labels: Record<Activity,string> = {active:"Ativo",listening:"Ouvindo",speaking:"Falando",thinking:"Pensando",researching:"Pesquisando",music:"Reproduzindo música"};
export function resolveActivity(flags:{listening?:boolean;speaking?:boolean;thinking?:boolean;researching?:boolean;music?:boolean}):Activity {
 return flags.speaking?"speaking":flags.listening?"listening":flags.music?"music":flags.researching?"researching":flags.thinking?"thinking":"active";
}
export type UpdateEvent = {id:number;event:string;base_sha:string;head_sha:string};
export type UpdatePhase = "idle" | "updating" | "failed";
// Only an explicit installation start (not discovery, approval, or bootstrap
// backup) means an update is in progress. Never infer success from time.
export function resolveUpdatePhase(events: readonly UpdateEvent[], previous:UpdatePhase="idle"):UpdatePhase {
 const start=events.filter(e=>e.event==="installation_started").sort((a,b)=>b.id-a.id)[0];
 // A truncated or temporarily empty journal cannot certify a known ongoing update.
 if(!start)return previous;
 const terminal=events.filter(e=>e.id>start.id&&e.base_sha===start.base_sha&&e.head_sha===start.head_sha&&["deployed","rolled_back","blocked","cancelled"].includes(e.event)).sort((a,b)=>b.id-a.id)[0];
 return !terminal?"updating":terminal.event==="deployed"?"idle":"failed";
}
export function evolutionMix(phase:UpdatePhase):number {return phase==="updating"?1:0;}
export const environments=["Nebulosa","Constelação","Aurora","Horizonte","Minimalista"] as const;
export type Environment=typeof environments[number];
export type SpectralPreferences={environment:Environment;size:number;brightness:number;density:number;speed:number;motion:boolean;ambientMotion:boolean;depth?:boolean;musicVisual?:boolean};
export const defaults:SpectralPreferences={environment:"Nebulosa",size:100,brightness:45,density:45,speed:50,motion:true,ambientMotion:true,depth:false,musicVisual:true};
export function parsePreferences(raw:string|null):SpectralPreferences {
 try {
  const p=JSON.parse(raw??"null"); if(!p||typeof p!=="object")return {...defaults};
  const limit=(v:unknown,lo:number,hi:number,d:number)=>typeof v==="number"&&Number.isFinite(v)?Math.max(lo,Math.min(hi,v)):d;
  return {environment:environments.includes(p.environment)?p.environment:defaults.environment,size:limit(p.size,65,130,100),brightness:limit(p.brightness,0,100,45),density:limit(p.density,0,100,45),speed:limit(p.speed,10,100,50),motion:typeof p.motion==="boolean"?p.motion:true,ambientMotion:typeof p.ambientMotion==="boolean"?p.ambientMotion:true,depth:p.depth===true,musicVisual:p.musicVisual!==false};
 } catch{return {...defaults};}
}
