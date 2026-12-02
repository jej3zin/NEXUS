import {playWave, soundVolume} from "./profileSounds";
export type ChatSound = "send" | "attach" | "remove" | "cancel";
export type ChatSoundPreferences = {enabled:boolean;volume:number};
export const defaultChatSound: ChatSoundPreferences={enabled:true,volume:35};

export function parseChatSound(value:unknown):ChatSoundPreferences {
 const p=value as Partial<ChatSoundPreferences>|null;
 return {enabled:p?.enabled!==false,volume:typeof p?.volume==="number"&&Number.isFinite(p.volume)?Math.max(0,Math.min(100,p.volume)):35};
}

let context:AudioContext|undefined;
let last=0;
const notes:Record<ChatSound,readonly [number,number]>={send:[440,660],attach:[520,700],remove:[520,350],cancel:[350,260]};

// Only generated, short local tones. No assets, microphone or network.
// Respect communication, music and Do Not Disturb.
export function playChatSound(kind:ChatSound,prefs:ChatSoundPreferences,suppressed:boolean){
 if(!prefs.enabled||prefs.volume<=0||suppressed||document.hidden)return;
 let quiet=false;
 try{quiet=JSON.parse(localStorage.getItem("nexus.notifications.preferences.v1")??"null")?.quiet===true;}catch{}
 if(quiet||performance.now()-last<100)return;
 last=performance.now();
 const volume=prefs.volume*soundVolume()/100;
 if(playWave("interaction",volume))return;
 try{
  context??=new AudioContext();
  const ctx=context;
  const tone=()=>{if(ctx.state!=="running")return;const now=ctx.currentTime;
   const oscillator=ctx.createOscillator(),gain=ctx.createGain();
   oscillator.type="sine";oscillator.frequency.setValueAtTime(notes[kind][0],now);
   oscillator.frequency.exponentialRampToValueAtTime(notes[kind][1],now+.065);
   gain.gain.setValueAtTime(.0001,now);gain.gain.exponentialRampToValueAtTime(.04*volume/100,now+.008);
   gain.gain.exponentialRampToValueAtTime(.0001,now+.09);
   oscillator.connect(gain).connect(ctx.destination);
   oscillator.onended=()=>{oscillator.disconnect();gain.disconnect();};
   oscillator.start(now);oscillator.stop(now+.10);
  };
  if(ctx.state==="running")tone();else void ctx.resume().then(tone).catch(()=>{});
 }catch{/* sound support is optional; never block the chat */}
}
