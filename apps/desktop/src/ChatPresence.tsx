import {useEffect,useState,useSyncExternalStore,type CSSProperties} from "react";
import {activeProfile,readAvatar,defaultFigure,AVATAR_CHANGED,AVATAR_PRESETS} from "./avatarPreferences";
import {DOT_KEY,parseDots,type Dot} from "./unifiedCapabilities";
import {dotPhaseLabels,observedDotPhase,readDotActivity,subscribeDotActivity} from "./dotActivity";
function readDots():Dot[]|null{try{return parseDots(JSON.parse(localStorage.getItem(DOT_KEY)??"[]"));}catch{return null;}}
export function ChatPresence({activityLabel}:{activityLabel:string}){
 const [avatar,setAvatar]=useState(()=>readAvatar(activeProfile()));
 const [dots,setDots]=useState(readDots);
 const activity=useSyncExternalStore(subscribeDotActivity,readDotActivity,readDotActivity);
 useEffect(()=>{
  function sync(){setAvatar(readAvatar(activeProfile()));setDots(readDots());}
  function storage(event:StorageEvent){if(event.key===DOT_KEY||event.key===null)sync();}
  window.addEventListener(AVATAR_CHANGED,sync);window.addEventListener("storage",storage);
  window.addEventListener("focus",sync);document.addEventListener("visibilitychange",sync);
  return()=>{window.removeEventListener(AVATAR_CHANGED,sync);window.removeEventListener("storage",storage);window.removeEventListener("focus",sync);document.removeEventListener("visibilitychange",sync);};
 },[]);
 const figure=avatar.figure??defaultFigure(avatar.preset);
 return <aside className="chat-presence" aria-label="Avatar e atividade dos Dots">
  <h2>NEXUS</h2><div className="chat-avatar-stage">
   {avatar.preset==="spectral"?<div className="chat-spectral-avatar" aria-hidden="true"><i/></div>:
    <div className="wardrobe-figure" aria-hidden="true" data-outfit={figure.outfit} data-accessory={figure.accessory}
      style={{"--height":0.85+figure.height*.075,"--shoulders":(41+figure.build*8)+"%","--bust":(37+figure.bust*7)+"%","--hips":(36+figure.hips*8)+"%","--hair":(27+figure.hair*13)+"%","--face":["45%","50%","22%"][figure.face]} as CSSProperties}>
     <i className="wardrobe-hair"/><i className="wardrobe-body"/><i className="wardrobe-face"/><i className="wardrobe-accessory"/>
    </div>}
  </div>
  <p className="chat-avatar-name">{avatar.nickname.trim()||AVATAR_PRESETS[avatar.preset]}</p><p className="chat-avatar-state" role="status">{activityLabel}</p>
  <section className="chat-dot-list" aria-label="Estados dos Dots">
   <h2>Dots</h2>
   {dots===null?<p role="alert">Referências locais indisponíveis.</p>:dots.length===0?<p>Nenhum Dot cadastrado.</p>:<ul>{dots.map(dot=>{const phase=observedDotPhase(dot,activity);return <li key={dot.id}><i className="chat-dot-indicator" data-phase={phase} aria-hidden="true"/><div><strong>{dot.label}</strong><span>{dotPhaseLabels[phase]}</span></div></li>;})}</ul>}
   <small>Atividade observada nesta sessão. Sem confirmação não implica disponibilidade.</small>
  </section>
 </aside>;
}
