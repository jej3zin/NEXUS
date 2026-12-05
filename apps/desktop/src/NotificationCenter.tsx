import {mergeOperationalNotices} from "./operationalNotices";
import {playWave,soundVolume} from "./profileSounds";
import {appearanceVoice} from "./avatarPreferences";
import {TimelinePanel, type TimelineEvent} from "./TimelinePanel";
import {memoryChanged} from "./memoryChanged";
import {useEffect,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {Bell,CheckCircle,AlertTriangle,XCircle,Sparkles,ShieldAlert,Info,X} from "lucide-react";
import {mergeNotice,noticeDefaults,noticeDurations,noticeEvent,pending,positions,readNoticePrefs,readNotices,type Notice,type NoticePreferences} from "./notifications";
const icons={info:Info,success:CheckCircle,evolution:Sparkles,warning:AlertTriangle,error:XCircle,authorization:ShieldAlert};
const labels={info:"Informação",success:"Sucesso",evolution:"Evolução",warning:"Atenção",error:"Erro",authorization:"Autorização"};
const positionLabels=["Superior esquerda","Superior central","Superior direita","Inferior esquerda","Inferior central","Inferior direita"];
export function NotificationCenter({open,onClose,onUnread,onGuardian,music=false,communication=false,updateEvents=[],updateAvailable=false}:{open:boolean;onClose:()=>void;onUnread:(n:number)=>void;onGuardian:()=>void;music?:boolean;communication?:boolean;updateEvents?:{id:number;timestamp:string;actor:string;event:string;head_sha:string}[];updateAvailable?:boolean}){
 const [list,setList]=useState(readNotices);
 const [timeline,setTimeline]=useState<TimelineEvent[]>([]);
 const [timelineError,setTimelineError]=useState("");
 useEffect(()=>{if(!open)return;let alive=true,busy=false;async function refresh(){if(busy||document.hidden)return;busy=true;try{const data=await invoke<{events:typeof timeline}>("backend_home_timeline");if(alive){setTimeline(data.events);setTimelineError("");}}catch{if(alive)setTimelineError("Timeline local indisponível.");}finally{busy=false;}}void refresh();const timer=window.setInterval(refresh,30000);return()=>{alive=false;clearInterval(timer);};},[open]);
 const [prefs,setPrefs]=useState(readNoticePrefs);
 // Poll the lightweight local snapshot, not the Git/maintenance review.
 const [operationalError,setOperationalError]=useState(false);
 useEffect(()=>{
  let alive=true,busy=false;
  async function refresh(){
   if(busy)return;
   busy=true;
   try{
    const snapshot=await invoke<unknown>("backend_operational_alerts");
    if(!alive)return;
    const at=Date.now();
    setList(old=>mergeOperationalNotices(old,snapshot,at));
    setOperationalError(false);
   }catch{if(alive)setOperationalError(true);}
   finally{busy=false;}
  }
  void refresh();
  const timer=window.setInterval(refresh,60000);
  return()=>{alive=false;window.clearInterval(timer);};
 },[]);

 const [now,setNow]=useState(Date.now);
 const [storageError,setStorageError]=useState(false);
 const [lastSound,setLastSound]=useState("");
 const [channelError,setChannelError]=useState("");
 const [reviewError,setReviewError]=useState("");
 const [reviewBusy,setReviewBusy]=useState("");
 const [projects,setProjects]=useState<{id:string;objective:string;state:string}[]>([]);
 const [projectDetail,setProjectDetail]=useState<{id:string;objective:string;state:string;tasks:{key:string;definition:{title:string;acceptance:string;kind:string;arguments:unknown;depends_on:string[]}}[];plan:{risks:string[];assumptions:string[]}}|null>(null);
 const [projectError,setProjectError]=useState("");
 const [projectBusy,setProjectBusy]=useState(false);
 useEffect(()=>{if(!open)return;let alive=true,busy=false;async function refresh(){if(busy||document.hidden)return;busy=true;try{const rows=await invoke<typeof projects>("backend_projects",{action:"list",project:"",key:"",payload:{}});if(alive){setProjects(rows.filter(p=>p.state==="draft"));setProjectError("");}}catch{if(alive)setProjectError("Projetos pendentes indisponíveis.");}finally{busy=false;}}void refresh();const timer=window.setInterval(refresh,30000);return()=>{alive=false;clearInterval(timer);};},[open]);
 async function reviewProject(id:string){setProjectBusy(true);setProjectError("");try{const result=await invoke<NonNullable<typeof projectDetail>>("backend_projects",{action:"get",project:id,key:"",payload:{}});if(result.state!=="draft")throw Error();setProjectDetail(result);}catch{setProjectError("O plano não está disponível para revisão.");}finally{setProjectBusy(false);}}
 async function decideProject(action:"approve"|"cancel"){const p=projectDetail;if(!p||projectBusy||!window.confirm(action==="approve"?"Aprovar este plano revisado? A aprovação não inicia execução automaticamente.":"Recusar e cancelar este plano?"))return;setProjectBusy(true);try{await invoke("backend_projects",{action,project:p.id,key:"",payload:{confirmed:true}});const result=await invoke<NonNullable<typeof projectDetail>>("backend_projects",{action:"get",project:p.id,key:"",payload:{}});if(result.state!==(action==="approve"?"active":"cancelled"))throw Error();setProjectDetail(null);setProjects(old=>old.filter(x=>x.id!==p.id));}catch{setProjectError("Decisão não confirmada. Consulte o estado antes de repetir.");}finally{setProjectBusy(false);}}
 const [proposals,setProposals]=useState<{id:string;kind:string;content:string;state:string;source:string}[]>([]);
 useEffect(()=>{const handler=(event:Event)=>{const n=(event as CustomEvent<Notice>).detail;if(!n||typeof n.id!=="string"||!Object.hasOwn(noticeDurations,n.category))return;setNow(Date.now());setList(old=>{const current=n.source==="guardian"&&n.title==="Guardian retomado"?old.map(x=>x.source==="guardian"&&x.critical?{...x,resolved:"retomado",dismissed:true}:x):old;return mergeNotice(current,n,prefs.group);});};window.addEventListener(noticeEvent,handler);return()=>window.removeEventListener(noticeEvent,handler);},[prefs.group]);
 useEffect(()=>{try{localStorage.setItem("nexus.notifications.v1",JSON.stringify(list));setStorageError(false);}catch{setStorageError(true);}onUnread(list.filter(n=>!n.read).length);},[list,onUnread]);
 useEffect(()=>{try{localStorage.setItem("nexus.notifications.preferences.v1",JSON.stringify(prefs));}catch{setStorageError(true);}},[prefs]);
 useEffect(()=>{const deadline=list.filter(n=>!pending(n)&&!n.dismissed&&n.at+noticeDurations[n.category]>now).map(n=>n.at+noticeDurations[n.category]);if(!deadline.length)return;const timer=window.setTimeout(()=>setNow(Date.now()),Math.max(1,Math.min(...deadline)-Date.now()));return()=>clearTimeout(timer);},[list,now]);
 useEffect(()=>{const n=list[0];if(!n||n.id===lastSound)return;setLastSound(n.id);if(Date.now()-n.at>1500||prefs.quiet||music||communication)return;
  if(prefs.native)void invoke("desktop_notification",{title:n.title,message:n.message,category:n.category}).catch(()=>setChannelError("Canal nativo indisponível."));
  if(prefs.voice&&n.category!=="info")void invoke<{stopped:boolean}>("backend_guardian",{action:"status"}).then(g=>{if(g.stopped!==false)return;return invoke<{synthesis:boolean}>("voice_capabilities").then(c=>{if(c.synthesis)return invoke("voice_speak",{voice:appearanceVoice(),rate:100,volume:65,text:n.title.slice(0,120)});});}).catch(()=>setChannelError("Canal de voz local indisponível, bloqueado ou ocupado."));
  if(!prefs.sound)return;
  const volume=soundVolume();
  if(playWave(n.category==="success"?"completion":"notice",volume))return;
  // Local, non-network notification tone. Playback may be blocked until user interaction.
  try{const ctx=new AudioContext();const o=ctx.createOscillator(),g=ctx.createGain();o.frequency.value=n.category==="error"?320:660;g.gain.setValueAtTime(.035*volume/100,ctx.currentTime);g.gain.exponentialRampToValueAtTime(.001,ctx.currentTime+.15);o.connect(g).connect(ctx.destination);o.onended=()=>void ctx.close();void ctx.resume().then(()=>{o.start();o.stop(ctx.currentTime+.16);}).catch(()=>void ctx.close());}catch{/* audio unavailable */}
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
   if(decision==="approved")memoryChanged();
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
   {operationalError&&<p role="status">Diagnóstico operacional indisponível ou pausado. Avisos anteriores não foram encerrados.</p>}
   <details><summary>Personalização</summary>
    <label>Posição <select value={prefs.position} onChange={e=>update({position:e.target.value as NoticePreferences["position"]})}>{positions.map((p,i)=><option key={p} value={p}>{positionLabels[i]}</option>)}</select></label>
    {([["visual","Visuais"],["sound","Sons"],["voice","Voz"],["native","Linux"],["group","Agrupamento"],["quiet","Não perturbe"]] as const).map(([key,label])=><label key={key}><input type="checkbox" checked={prefs[key]} onChange={e=>update({[key]:e.target.checked})}/>{label}</label>)}
    <small>Voz e avisos nativos usam exclusivamente serviços locais; avisos comuns não interrompem música ou comunicação.</small>{channelError&&<p role="status">{channelError}</p>}
    <button type="button" onClick={()=>setPrefs({...noticeDefaults})}>Restaurar padrões</button>
   </details>
   {reviewError&&<p role="status">{reviewError}</p>}
   {proposals.map(p=><article key={p.id} className="notice-record" data-category="authorization"><strong>Revisão de aprendizado · {p.kind}</strong><p>{p.content}</p><small>Fonte: {p.source}</small><button type="button" disabled={!!reviewBusy} onClick={()=>void decide(p.id,"approved")}>Aprovar</button><button type="button" disabled={!!reviewBusy} onClick={()=>void decide(p.id,"rejected")}>Recusar</button></article>)}
   <details><summary>Planos aguardando revisão ({projects.length})</summary>{projectError&&<p role="status">{projectError}</p>}{projects.map(p=><article className="notice-record" data-category="authorization" key={p.id}><strong>{p.objective}</strong><button type="button" disabled={projectBusy} onClick={()=>void reviewProject(p.id)}>Revisar plano</button></article>)}{projectDetail&&<article><h3>{projectDetail.objective}</h3>{projectDetail.plan.risks.map((risk,i)=><p key={i}>Risco: {risk}</p>)}{projectDetail.plan.assumptions.map((assumption,i)=><p key={i}>Hipótese: {assumption}</p>)}{projectDetail.tasks.map(t=><section key={t.key}><strong>{t.definition.title}</strong><p>{t.definition.acceptance} · {t.definition.kind}</p><p>Dependências: {t.definition.depends_on.join(", ")||"nenhuma"}</p><pre>{JSON.stringify(t.definition.arguments,null,2)}</pre></section>)}<button type="button" disabled={projectBusy} onClick={()=>void decideProject("approve")}>Aprovar plano revisado</button><button type="button" disabled={projectBusy} onClick={()=>void decideProject("cancel")}>Recusar e cancelar plano</button><button type="button" onClick={()=>setProjectDetail(null)}>Fechar revisão</button></article>}</details>
   <button type="button" onClick={()=>setList(old=>old.map(n=>({...n,read:true})))}>Marcar como lidas</button>
   <button type="button" onClick={()=>setList(old=>old.filter(pending))}>Limpar avisos comuns</button>
   <TimelinePanel events={timeline} updates={updateEvents} updateAvailable={updateAvailable} error={timelineError}/>
   {list.length===0&&<p>Nenhum aviso registrado.</p>}
   {list.map(n=><article key={n.id} data-category={n.category} className="notice-record"><strong>{labels[n.category]} · {n.title}</strong><p>{n.message}</p><small>{new Date(n.at).toLocaleString()} · {n.source??"Interface local"}{pending(n)?" · Revisão necessária":n.resolved?" · "+n.resolved:""}</small>{!n.read&&<button type="button" onClick={()=>mark(n.id)}>Marcar lida</button>}{n.category==="authorization"&&!n.resolved&&<button type="button" onClick={onGuardian}>Abrir Guardian</button>}</article>)}
  </aside>}
 </>;
}
