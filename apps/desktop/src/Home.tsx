import {useEffect,useState,type CSSProperties} from "react";
import {Settings2} from "lucide-react";
import {defaults,environments,evolutionMix,labels,parsePreferences,type Activity,type SpectralPreferences} from "./spectralState";
import "./spectral.css";

const key="nexus.spectral.preferences.v1";
function readPreferences(){try{return parsePreferences(localStorage.getItem(key));}catch{return {...defaults};}}
const stars=Array.from({length:64},(_,i)=>({x:((i*73+13)%997)/9.97,y:((i*137+53)%991)/9.91,r:.08+(i%4)*.045}));
type Props={api:boolean|null;activity?:Activity;conversation?:boolean;successfulUpdateAt?:number;audioBands?:readonly number[]};
export function Home({api,activity="active",conversation=false,successfulUpdateAt,audioBands=[]}:Props){
 const [prefs,setPrefs]=useState(readPreferences);
 const [elapsed,setElapsed]=useState(Infinity);
 const [reduced,setReduced]=useState(()=>window.matchMedia("(prefers-reduced-motion: reduce)").matches);
 const [visible,setVisible]=useState(()=>!document.hidden);
 useEffect(()=>{const m=window.matchMedia("(prefers-reduced-motion: reduce)");const change=()=>setReduced(m.matches);m.addEventListener("change",change);return()=>m.removeEventListener("change",change);},[]);
 useEffect(()=>{const change=()=>setVisible(!document.hidden);document.addEventListener("visibilitychange",change);return()=>document.removeEventListener("visibilitychange",change);},[]);
 useEffect(()=>{try{localStorage.setItem(key,JSON.stringify(prefs));}catch{/* session-only */}},[prefs]);
 useEffect(()=>{
  if(successfulUpdateAt===undefined||!Number.isFinite(successfulUpdateAt)){setElapsed(Infinity);return;}
  let frame=0;let timer:number|undefined;
  function tick(){const t=performance.now()-successfulUpdateAt!;setElapsed(t);if(t<3000&&t>=0)frame=requestAnimationFrame(tick);}
  tick();const remaining=3000-(performance.now()-successfulUpdateAt);
  if(remaining>0)timer=window.setTimeout(()=>setElapsed(Infinity),remaining);
  return()=>{cancelAnimationFrame(frame);if(timer!==undefined)clearTimeout(timer);};
 },[successfulUpdateAt]);
 const gold=evolutionMix(elapsed);
 const evolving=elapsed>=0&&elapsed<3000;
 const mix=(a:number,b:number)=>Math.round(a+(b-a)*gold);
 const color=`rgb(${mix(161,244)},${mix(91,194)},${mix(244,77)})`;
 const motion=prefs.motion&&!reduced&&visible;
 const ambientMotion=prefs.ambientMotion&&!reduced&&visible;
 const settings=(p:Partial<SpectralPreferences>)=>setPrefs(old=>({...old,...p}));
 const style={"--spectral":color,"--orb-size":`${3*prefs.size}px`,"--ambient":(prefs.brightness/100)*(conversation ? .3 : 1),"--orb-light":.4+.6*prefs.brightness/100,"--cycle":`${Math.max(1,8-prefs.speed*.065)}s`} as CSSProperties;
 const count=Math.round(stars.length*prefs.density/100);
 const particles=stars.slice(0,count);
 return <section className="spectral-home" aria-label="Início" data-conversation={conversation} data-motion={motion} data-ambient-motion={ambientMotion} data-activity={activity} style={style}>
  <div className="spectral-field" data-env={prefs.environment} aria-hidden="true">
   {prefs.environment==="Horizonte"&&<div className="spectral-grid"/>}
   {prefs.environment!=="Minimalista"&&<svg className="spectral-stars" viewBox="0 0 100 100" preserveAspectRatio="none">
    {prefs.environment==="Constelação"&&particles.slice(1).map((p,i)=><line key={i} x1={particles[i].x} y1={particles[i].y} x2={p.x} y2={p.y}/>)}
    {particles.map((p,i)=><circle key={i} className="spectral-star" cx={p.x} cy={p.y} r={p.r}/>)}
   </svg>}
  </div>
  <svg className="spectral-orb" viewBox="0 0 300 300" aria-hidden="true">
   <g className="spectral-rings">
    <circle className="spectral-ring" cx="150" cy="150" r="87"/>
    {[102,117,132].map((radius,i)=><circle key={radius} className="spectral-orbit" cx="150" cy="150" r={radius} opacity={.8-i*.18}/>)}
    {[96,110,126].map((radius,i)=><circle key={radius} className="spectral-arc" cx="150" cy="150" r={radius} strokeDashoffset={i*47}/>)}
    {(activity==="speaking"||activity==="listening")&&<circle className="spectral-wave" cx="150" cy="150" r="102"/>}
    {activity==="music"&&audioBands.slice(0,64).map((value,i,all)=>{const a=i/all.length*Math.PI*2;const v=Number.isFinite(value)?Math.max(0,Math.min(1,value)):0;return <line key={i} x1={150+90*Math.cos(a)} y1={150+90*Math.sin(a)} x2={150+(90+38*v)*Math.cos(a)} y2={150+(90+38*v)*Math.sin(a)} strokeWidth="2"/>;})}
    {evolving&&motion&&<circle cx="150" cy="150" r={87+42*gold} opacity={gold*.6}/>}
   </g>
   <circle className="spectral-center" cx="150" cy="150" r="3.3"/>
  </svg>
  <p className="spectral-status" role="status" title={api===false?"Backend local indisponível":api===null?"Backend a verificar":undefined}>{evolving?"Evoluindo":labels[activity]}</p>
  <details className="spectral-settings"><summary aria-label="Personalizar espectro" title="Personalizar espectro"><Settings2 size={17}/></summary>
   <label>Ambiente <select value={prefs.environment} onChange={e=>settings({environment:e.target.value as SpectralPreferences["environment"]})}>{environments.map(v=><option key={v}>{v}</option>)}</select></label>
   {([["size","Tamanho",65,130],["brightness","Luminosidade",0,100],["density","Partículas",0,100],["speed","Velocidade",10,100]] as const).map(([name,label,min,max])=><label key={name}>{label}<input type="range" min={min} max={max} value={prefs[name]} onChange={e=>settings({[name]:Number(e.target.value)})}/></label>)}
   <label>Animações <input type="checkbox" checked={prefs.motion} onChange={e=>settings({motion:e.target.checked})}/></label>
   <label>Movimento ambiental <input type="checkbox" checked={prefs.ambientMotion} onChange={e=>settings({ambientMotion:e.target.checked})}/></label>
   <button type="button" onClick={()=>setPrefs({...defaults})}>Restaurar padrões</button>
  </details>
 </section>;
}
