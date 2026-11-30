import {useEffect,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {Bell,CheckCircle,AlertTriangle,XCircle,Sparkles,ShieldAlert,Info,X} from "lucide-react";
import {mergeNotice,noticeDefaults,noticeDurations,noticeEvent,pending,positions,readNoticePrefs,readNotices,type Notice,type NoticePreferences} from "./notifications";
const icons={info:Info,success:CheckCircle,evolution:Sparkles,warning:AlertTriangle,error:XCircle,authorization:ShieldAlert};
const labels={info:"Informação",success:"Sucesso",evolution:"Evolução",warning:"Atenção",error:"Erro",authorization:"Autorização"};
const positionLabels=["Superior esquerda","Superior central","Superior direita","Inferior esquerda","Inferior central","Inferior direita"];
export function NotificationCenter({open,onClose,onUnread,onGuardian,music=false,communication=false,updateEvents=[],updateAvailable=false}:{open:boolean;onClose:()=>void;onUnread:(n:number)=>void;onGuardian:()=>void;music?:boolean;communication?:boolean;updateEvents?:{id:number;timestamp:string;actor:string;event:string;head_sha:string}[];updateAvailable?:boolean}){
 const [list,setList]=useState(readNotices);
 const [prefs,setPrefs]=useState(readNoticePrefs);
 const [now,setNow]=useState(Date.now);
 const [storageError,setStorageError]=useState(false);
 const [lastSound,setLastSound]=useState("");
 const [channelError,setChannelError]=useState("");
 useEffect(()=>{const handler=(event:Event)=>{const n=(event as CustomEvent<Notice>).detail;if(!n||typeof n.id!=="string"||!Object.hasOwn(noticeDurations,n.category))return;setNow(Date.now());setList(old=>mergeNotice(old,n,prefs.group));};window.addEventListener(noticeEvent,handler);return()=>window.removeEventListener(noticeEvent,handler);},[prefs.group]);
 useEffect(()=>{try{localStorage.setItem("nexus.notifications.v1",JSON.stringify(list));setStorageError(false);}catch{setStorageError(true);}onUnread(list.filter(n=>!n.read).length);},[list,onUnread]);
 useEffect(()=>{try{localStorage.setItem("nexus.notifications.preferences.v1",JSON.stringify(prefs));}catch{setStorageError(true);}},[prefs]);
 useEffect(()=>{const deadline=list.filter(n=>!pending(n)&&!n.dismissed&&n.at+noticeDurations[n.category]>now).map(n=>n.at+noticeDurations[n.category]);if(!deadline.length)return;const timer=window.setTimeout(()=>setNow(Date.now()),Math.max(1,Math.min(...deadline)-Date.now()));return()=>clearTimeout(timer);},[list,now]);
 useEffect(()=>{const n=list[0];if(!n||n.id===lastSound)return;setLastSound(n.id);if(Date.now()-n.at>1500||prefs.quiet||music||communication)return;
  if(prefs.native)void invoke("desktop_notification",{title:n.title,message:n.message,category:n.category}).catch(()=>setChannelError("Canal nativo indisponível."));
  if(prefs.voice&&n.category!=="info")void invoke<{synthesis:boolean}>("voice_capabilities").then(c=>{if(c.synthesis)return invoke("voice_speak",{voice:"pt-BR",rate:100,volume:65,text:n.title.slice(0,120)});}).catch(()=>setChannelError("Canal de voz local indisponível ou ocupado."));
  if(!prefs.sound)return;
  // Local, non-network notification tone. Playback may be blocked until user interaction.
  try{const ctx=new AudioContext();const o=ctx.createOscillator(),g=ctx.createGain();o.frequency.value=n.category==="error"?320:660;g.gain.setValueAtTime(.035,ctx.currentTime);g.gain.exponentialRampToValueAtTime(.001,ctx.currentTime+.15);o.connect(g).connect(ctx.destination);o.onended=()=>void ctx.close();void ctx.resume().then(()=>{o.start();o.stop(ctx.currentTime+.16);}).catch(()=>void ctx.close());}catch{/* audio unavailable */}
 },[list,lastSound,prefs.quiet,prefs.sound,prefs.native,prefs.voice,music,communication]);
 const update=(patch:Partial<NoticePreferences>)=>setPrefs(old=>({...old,...patch}));
 function dismiss(id:string){setList(old=>old.map(n=>n.id===id?{...n,dismissed:true,read:true}:n));}
 function mark(id:string){setList(old=>old.map(n=>n.id===id?{...n,read:true}:n));}
 const visible=list.filter(n=>!n.dismissed&&(pending(n)||(prefs.visual&&!prefs.quiet&&now-n.at<noticeDurations[n.category]))).slice(0,3);
 return <>
  <div className={"notice-stack "+prefs.position} aria-label="Notificações recentes">
   {visible.map(n=>{const Icon=icons[n.category];return <article key={n.id} className="notice" data-category={n.category} role={pending(n)?"alert":"status"}><Icon size={18}/><div><strong>{n.title}{(n.count??1)>1?" ×"+n.count:""}</strong><p>{n.message}</p>{n.category==="authorization"&&<button type="button" onClick={onGuardian}>Revisar no Guardian</button>}</div><button type="button" aria-label="Fechar aviso" onClick={()=>dismiss(n.id)}><X size={15}/></button></article>;})}
  </div>
  {open&&<aside className="notice-center" aria-label="Central de notificações">
   <header><Bell size={18}/><strong>Notificações</strong><button type="button" onClick={onClose} aria-label="Fechar central"><X size={18}/></button></header>
   {storageError&&<p role="alert">Persistência local indisponível.</p>}
   <details><summary>Personalização</summary>
    <label>Posição <select value={prefs.position} onChange={e=>update({position:e.target.value as NoticePreferences["position"]})}>{positions.map((p,i)=><option key={p} value={p}>{positionLabels[i]}</option>)}</select></label>
    {([["visual","Visuais"],["sound","Sons"],["voice","Voz"],["native","Linux"],["group","Agrupamento"],["quiet","Não perturbe"]] as const).map(([key,label])=><label key={key}><input type="checkbox" checked={prefs[key]} onChange={e=>update({[key]:e.target.checked})}/>{label}</label>)}
    <small>Voz e avisos nativos usam exclusivamente serviços locais; avisos comuns não interrompem música ou comunicação.</small>{channelError&&<p role="status">{channelError}</p>}
    <button type="button" onClick={()=>setPrefs({...noticeDefaults})}>Restaurar padrões</button>
   </details>
   <button type="button" onClick={()=>setList(old=>old.map(n=>({...n,read:true})))}>Marcar como lidas</button>
   <button type="button" onClick={()=>setList(old=>old.filter(pending))}>Limpar avisos comuns</button>
   <details><summary>Timeline · últimos 7 dias</summary>
    {!updateAvailable&&<p>Registro de atualizações ainda indisponível no backend.</p>}
    {updateEvents.map(e=><p key={e.id}>{new Date(e.timestamp).toLocaleString()} · {e.actor==="user"?"Usuário":"NEXUS"} · {e.event} · {e.head_sha.slice(0,12)}</p>)}
    {list.filter(n=>Date.now()-n.at<=7*86400000).map(n=><p key={n.id}>{new Date(n.at).toLocaleString()} · {n.title} · {n.source??"Interface local"}</p>)}
    <small>Histórico visual, não substitui auditoria do Guardian.</small>
   </details>
   {list.length===0&&<p>Nenhum aviso registrado.</p>}
   {list.map(n=><article key={n.id} data-category={n.category} className="notice-record"><strong>{labels[n.category]} · {n.title}</strong><p>{n.message}</p><small>{new Date(n.at).toLocaleString()} · {n.source??"Interface local"}{pending(n)?" · Revisão necessária":""}</small>{!n.read&&<button type="button" onClick={()=>mark(n.id)}>Marcar lida</button>}{n.category==="authorization"&&<button type="button" onClick={onGuardian}>Abrir Guardian</button>}</article>)}
  </aside>}
 </>;
}
