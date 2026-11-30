import {useEffect,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {Bell,CheckCircle,AlertTriangle,XCircle,Sparkles,ShieldAlert,Info,X} from "lucide-react";
import {mergeNotice,noticeDefaults,noticeDurations,noticeEvent,pending,positions,readNoticePrefs,readNotices,type Notice,type NoticePreferences} from "./notifications";
const icons={info:Info,success:CheckCircle,evolution:Sparkles,warning:AlertTriangle,error:XCircle,authorization:ShieldAlert};
const labels={info:"Informação",success:"Sucesso",evolution:"Evolução",warning:"Atenção",error:"Erro",authorization:"Autorização"};
const positionLabels=["Superior esquerda","Superior central","Superior direita","Inferior esquerda","Inferior central","Inferior direita"];
export function NotificationCenter({open,onClose,onUnread,onGuardian,music=false,communication=false,updateEvents=[],updateAvailable=false}:{open:boolean;onClose:()=>void;onUnread:(n:number)=>void;onGuardian:()=>void;music?:boolean;communication?:boolean;updateEvents?:{id:number;timestamp:string;actor:string;event:string;head_sha:string}[];updateAvailable?:boolean}){
 const [list,setList]=useState(readNotices);
 const [timeline,setTimeline]=useState<{id:string;timestamp:string;category:string;action:string;source:string}[]>([]);
 const [timelineError,setTimelineError]=useState("");
 useEffect(()=>{if(!open)return;let alive=true,busy=false;async function refresh(){if(busy||document.hidden)return;busy=true;try{const data=await invoke<{events:typeof timeline}>("backend_home_timeline");if(alive){setTimeline(data.events);setTimelineError("");}}catch{if(alive)setTimelineError("Timeline local indisponível.");}finally{busy=false;}}void refresh();const timer=window.setInterval(refresh,30000);return()=>{alive=false;clearInterval(timer);};},[open]);
 const [prefs,setPrefs]=useState(readNoticePrefs);
 const [now,setNow]=useState(Date.now);
 const [storageError,setStorageError]=useState(false);
 const [lastSound,setLastSound]=useState("");
 const [channelError,setChannelError]=useState("");
 const [reviewError,setReviewError]=useState("");
 const [reviewBusy,setReviewBusy]=useState("");
 const [proposals,setProposals]=useState<{id:string;kind:string;content:string;state:string;source:string}[]>([]);
 useEffect(()=>{const handler=(event:Event)=>{const n=(event as CustomEvent<Notice>).detail;if(!n||typeof n.id!=="string"||!Object.hasOwn(noticeDurations,n.category))return;setNow(Date.now());setList(old=>{const current=n.source==="guardian"&&n.title==="Guardian retomado"?old.map(x=>x.source==="guardian"&&x.critical?{...x,resolved:"retomado",dismissed:true}:x):old;return mergeNotice(current,n,prefs.group);});};window.addEventListener(noticeEvent,handler);return()=>window.removeEventListener(noticeEvent,handler);},[prefs.group]);
 useEffect(()=>{try{localStorage.setItem("nexus.notifications.v1",JSON.stringify(list));setStorageError(false);}catch{setStorageError(true);}onUnread(list.filter(n=>!n.read).length);},[list,onUnread]);
 useEffect(()=>{try{localStorage.setItem("nexus.notifications.preferences.v1",JSON.stringify(prefs));}catch{setStorageError(true);}},[prefs]);
 useEffect(()=>{const deadline=list.filter(n=>!pending(n)&&!n.dismissed&&n.at+noticeDurations[n.category]>now).map(n=>n.at+noticeDurations[n.category]);if(!deadline.length)return;const timer=window.setTimeout(()=>setNow(Date.now()),Math.max(1,Math.min(...deadline)-Date.now()));return()=>clearTimeout(timer);},[list,now]);
 useEffect(()=>{const n=list[0];if(!n||n.id===lastSound)return;setLastSound(n.id);if(Date.now()-n.at>1500||prefs.quiet||music||communication)return;
  if(prefs.native)void invoke("desktop_notification",{title:n.title,message:n.message,category:n.category}).catch(()=>setChannelError("Canal nativo indisponível."));
  if(prefs.voice&&n.category!=="info")void invoke<{stopped:boolean}>("backend_guardian",{action:"status"}).then(g=>{if(g.stopped!==false)return;return invoke<{synthesis:boolean}>("voice_capabilities").then(c=>{if(c.synthesis)return invoke("voice_speak",{voice:"pt-BR",rate:100,volume:65,text:n.title.slice(0,120)});});}).catch(()=>setChannelError("Canal de voz local indisponível, bloqueado ou ocupado."));
  if(!prefs.sound)return;
  // Local, non-network notification tone. Playback may be blocked until user interaction.
  try{const ctx=new AudioContext();const o=ctx.createOscillator(),g=ctx.createGain();o.frequency.value=n.category==="error"?320:660;g.gain.setValueAtTime(.035,ctx.currentTime);g.gain.exponentialRampToValueAtTime(.001,ctx.currentTime+.15);o.connect(g).connect(ctx.destination);o.onended=()=>void ctx.close();void ctx.resume().then(()=>{o.start();o.stop(ctx.currentTime+.16);}).catch(()=>void ctx.close());}catch{/* audio unavailable */}
 },[list,lastSound,prefs.quiet,prefs.sound,prefs.native,prefs.voice,music,communication]);
 useEffect(()=>{
  let alive=true,busy=false;
  async function refresh(){if(busy||document.hidden)return;busy=true;try{
   const values=await invoke<typeof proposals>("backend_learning",{action:"list",item:"",payload:{}});
   if(!alive)return;
   const rows=values.filter(p=>p&&typeof p.id==="string"&&typeof p.content==="string"&&typeof p.state==="string");
   setProposals(rows.filter(p=>p.state==="pending"));
   setList(old=>{
    let next=old.map(n=>{const id=n.source?.startsWith("learning:")?n.source.slice(9):"";const row=rows.find(p=>p.id===id);return row&&row.state!=="pending"&&!n.resolved?{...n,resolved:row.state,dismissed:true}:n;});
    for(const p of rows.filter(p=>p.state==="pending")){const id="learning:"+p.id;if(!next.some(n=>n.id===id))next=mergeNotice(next,{id,category:"authorization",title:"Revisão de aprendizado",message:"Uma proposta local aguarda decisão humana.",at:Date.now(),source:id},false);}
    return next.length===old.length&&next.every((x,i)=>x===old[i])?old:next;
   });
   setReviewError("");
  }catch{if(alive)setReviewError("Não foi possível verificar as propostas de aprendizado.");}finally{busy=false;}}
  void refresh();const timer=window.setInterval(refresh,20000);return()=>{alive=false;clearInterval(timer);};
 },[]);
 async function decide(id:string,decision:"approved"|"rejected"){
  if(reviewBusy)return;
  const p=proposals.find(x=>x.id===id);if(!p)return;
  const note=window.prompt((decision==="approved"?"Aprovar e adicionar à memória":"Rejeitar proposta")+"? Informe a justificativa.");if(!note?.trim())return;
  setReviewBusy(id);setReviewError("");
  try{
   await invoke("backend_learning",{action:"review",item:id,payload:{decision,note:note.trim().slice(0,2000)}});
   const rows=await invoke<typeof proposals>("backend_learning",{action:"list",item:"",payload:{}});
   const verified=rows.find(row=>row.id===id);
   if(verified?.state!==decision){setReviewError("Decisão ainda não confirmada pelo backend.");return;}
   setProposals(rows.filter(p=>p.state==="pending"));
   setList(old=>old.map(n=>n.source==="learning:"+id?{...n,resolved:decision,dismissed:true,read:true}:n));
  }catch{setReviewError("Não foi possível confirmar a decisão. Atualize a central antes de tentar novamente.");}
  finally{setReviewBusy("");}
 }
 const update=(patch:Partial<NoticePreferences>)=>setPrefs(old=>({...old,...patch}));
 function dismiss(id:string){setList(old=>old.map(n=>n.id===id?{...n,dismissed:true,read:true}:n));}
 function mark(id:string){setList(old=>old.map(n=>n.id===id?{...n,read:true}:n));}
 const visible=list.filter(n=>!n.dismissed&&(pending(n)||(prefs.visual&&!prefs.quiet&&now-n.at<noticeDurations[n.category]))).sort((a,b)=>Number(pending(b))-Number(pending(a))||b.at-a.at).slice(0,3);
 return <>
  <div className={"notice-stack "+prefs.position} aria-label="Notificações recentes">
   {visible.map(n=>{const Icon=icons[n.category];return <article key={n.id} className="notice" data-category={n.category} role={pending(n)?"alert":"status"}><Icon size={18}/><div><strong>{n.title}{(n.count??1)>1?" ×"+n.count:""}</strong><p>{n.message}</p>{n.category==="authorization"&&!n.resolved&&<button type="button" onClick={onGuardian}>Revisar no Guardian</button>}</div><button type="button" aria-label="Fechar aviso" onClick={()=>dismiss(n.id)}><X size={15}/></button></article>;})}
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
   {reviewError&&<p role="status">{reviewError}</p>}
   {proposals.map(p=><article key={p.id} className="notice-record" data-category="authorization"><strong>Revisão de aprendizado · {p.kind}</strong><p>{p.content}</p><small>Fonte: {p.source}</small><button type="button" disabled={!!reviewBusy} onClick={()=>void decide(p.id,"approved")}>Aprovar</button><button type="button" disabled={!!reviewBusy} onClick={()=>void decide(p.id,"rejected")}>Recusar</button></article>)}
   <button type="button" onClick={()=>setList(old=>old.map(n=>({...n,read:true})))}>Marcar como lidas</button>
   <button type="button" onClick={()=>setList(old=>old.filter(pending))}>Limpar avisos comuns</button>
   <details><summary>Timeline · últimos 7 dias</summary>
    {!updateAvailable&&<p>Registro de atualizações ainda indisponível no backend.</p>}
    {updateEvents.map(e=><p key={e.id}>{new Date(e.timestamp).toLocaleString()} · {e.actor==="user"?"Usuário":"NEXUS"} · {e.event} · {e.head_sha.slice(0,12)}</p>)}
    {timelineError&&<p role="status">{timelineError}</p>}
    {timeline.map(e=><p key={e.id}>{new Date(e.timestamp).toLocaleString()} · {e.category} · {e.action} · {e.source}</p>)}
    <small>Registros persistentes do backend, independentes da limpeza de avisos. Identidade do autor só é exibida quando a fonte a registra.</small>
   </details>
   {list.length===0&&<p>Nenhum aviso registrado.</p>}
   {list.map(n=><article key={n.id} data-category={n.category} className="notice-record"><strong>{labels[n.category]} · {n.title}</strong><p>{n.message}</p><small>{new Date(n.at).toLocaleString()} · {n.source??"Interface local"}{pending(n)?" · Revisão necessária":n.resolved?" · "+n.resolved:""}</small>{!n.read&&<button type="button" onClick={()=>mark(n.id)}>Marcar lida</button>}{n.category==="authorization"&&!n.resolved&&<button type="button" onClick={onGuardian}>Abrir Guardian</button>}</article>)}
  </aside>}
 </>;
}
