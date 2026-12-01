export type Activity = "active" | "listening" | "speaking" | "thinking" | "researching" | "music";
export const labels: Record<Activity,string> = {active:"Ativo",listening:"Ouvindo",speaking:"Falando",thinking:"Pensando",researching:"Pesquisando",music:"Reproduzindo música"};
export function resolveActivity(flags:{listening?:boolean;speaking?:boolean;thinking?:boolean;researching?:boolean;music?:boolean}):Activity {
 return flags.speaking?"speaking":flags.listening?"listening":flags.music?"music":flags.researching?"researching":flags.thinking?"thinking":"active";
}
export function evolutionMix(elapsed:number):number {
 const smooth=(n:number)=>n*n*(3-2*n);
 if(!Number.isFinite(elapsed)||elapsed<0||elapsed>=3000)return 0;
 if(elapsed<450)return smooth(elapsed/450);
 if(elapsed<=2450)return 1;
 return smooth((3000-elapsed)/550);
}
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

export const SPECTRAL_KEY = "nexus.spectral.preferences.v1";
export const presenceProfiles = {
  spectral: {label: "Espectral", brightness: 65, speed: 50},
  focus: {label: "Foco", brightness: 30, speed: 15},
  company: {label: "Companhia", brightness: 80, speed: 65},
  night: {label: "Noturno", brightness: 15, speed: 10},
} as const;

export function activePresence(preferences: SpectralPreferences) {
  return Object.values(presenceProfiles).find(profile =>
    profile.brightness === preferences.brightness && profile.speed === preferences.speed)?.label;
}
