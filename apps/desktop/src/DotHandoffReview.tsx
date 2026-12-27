import {useEffect,useRef,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {DOT_KEY,parseDots,type Dot} from "./unifiedCapabilities";
import {prepareDotHandoff,dotPreviewArgs,verifyDotReview,type DotReview} from "./dotHandoff";

export function DotHandoffReview({dot,onClose}:{dot:Dot;onClose:()=>void}){
 const [goal,setGoal]=useState(""),[review,setReview]=useState<DotReview|null>(null);
 const [busy,setBusy]=useState(false),[error,setError]=useState("");
 const active=useRef(true),epoch=useRef(0),lock=useRef(false);
 useEffect(()=>{
  active.current=true;
  function invalidate(){epoch.current++;setReview(null);setGoal("");setError("");}
  function hide(){if(document.hidden)invalidate();}
  function storage(e:StorageEvent){if(e.key===DOT_KEY||e.key===null)invalidate();}
  document.addEventListener("visibilitychange",hide);
  window.addEventListener("storage",storage);
  return()=>{active.current=false;epoch.current++;document.removeEventListener("visibilitychange",hide);window.removeEventListener("storage",storage);};
 },[]);
 function requireCurrent(){
  const saved=parseDots(JSON.parse(localStorage.getItem(DOT_KEY)??"[]")).find(row=>row.id===dot.id);
  if(!saved||JSON.stringify(saved)!==JSON.stringify(dot))throw Error("Dot changed");
 }
 async function preview(){
  if(lock.current||document.hidden)return;
  lock.current=true;setBusy(true);setReview(null);setError("");
  const seq=++epoch.current;
  try{
   requireCurrent();
   const intent=prepareDotHandoff(dot,goal);
   const result=await verifyDotReview(intent,await invoke<unknown>("backend_agents",dotPreviewArgs(intent)));
   requireCurrent();
   if(active.current&&seq===epoch.current&&!document.hidden)setReview(result);
  }catch{
   if(active.current&&seq===epoch.current)setError("Pré-validação negada, indisponível ou referência alterada. Verifique o Guardian e os perfis.");
  }finally{lock.current=false;if(active.current)setBusy(false);}
 }
 return <section aria-label="Revisão de encaminhamento do Dot">
  <h3>Encaminhar {dot.label}</h3>
  <p>{dot.agent} · {dot.provider} · <code>{dot.model}</code>{dot.skill?" · "+dot.skill:""}</p>
  <label>Objetivo <textarea maxLength={4000} value={goal} disabled={busy} onChange={e=>{epoch.current++;setGoal(e.target.value);setReview(null);setError("");}}/></label>
  <button type="button" disabled={busy||!goal.trim()} onClick={()=>void preview()}>Pré-validar encaminhamento local</button>
  <button type="button" onClick={onClose}>Fechar revisão</button>
  {error&&<p role="alert">{error}</p>}
  {review&&<div role="status">
   <p>Referências, permissões e estimativa de recursos conferidas no instante da revisão. Nenhuma tarefa criada, inferência ou habilidade executada.</p>
   <p>Revisões: especialista {review.agent_revision} · modelo {review.model_revision} · Guardian {review.guardian_epoch}.</p>
   <p>Objetivo SHA-256: <code>{review.goal_sha256}</code></p>
   <p>Execução ainda indisponível: o vínculo precisa ser preservado pela fila e revalidado antes de cada operação.</p>
  </div>}
 </section>;
}
