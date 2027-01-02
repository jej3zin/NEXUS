import {useEffect,useRef,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {DOT_KEY,parseDots,type Dot} from "./unifiedCapabilities";
import {beginDotOperation,finishDotOperation} from "./dotActivity";
import {prepareDotHandoff,dotPreviewArgs,verifyDotReview,dotDispatchArgs,verifyDotResult,parseDotPermissions,matchesDotPermission,dotPermissionsArgs,dotPermissionCapabilitiesArgs,canPersistDotPermission,type DotPermission,type DotReview,type ProjectDotProposal} from "./dotHandoff";

export function DotHandoffReview({dot,onClose,project}:{dot:Dot;onClose:()=>void;project?:ProjectDotProposal}){
 const [goal,setGoal]=useState(project?.goal??""),[review,setReview]=useState<DotReview|null>(null);
 const [permission,setPermission]=useState<DotPermission|null>(null),[persistent,setPersistent]=useState(false);
 const [answer,setAnswer]=useState<{id:string;result:string}|null>(null);
 const [busy,setBusy]=useState(false),[error,setError]=useState("");
 const active=useRef(true),epoch=useRef(0),lock=useRef(false);
 useEffect(()=>{if(!review)return;const ticket=beginDotOperation(dot,"awaiting");return()=>finishDotOperation(ticket,"unknown");},[dot,review]);
 useEffect(()=>{
  active.current=true;
  function invalidate(){epoch.current++;setReview(null);setPermission(null);setPersistent(false);setGoal(project?.goal??"");setError("");setAnswer(null);}
  function hide(){if(document.hidden)invalidate();}
  function storage(e:StorageEvent){if(e.key===DOT_KEY||e.key===null)invalidate();}
  document.addEventListener("visibilitychange",hide);
  window.addEventListener("storage",storage);
  return()=>{active.current=false;epoch.current++;document.removeEventListener("visibilitychange",hide);window.removeEventListener("storage",storage);};
 },[project]);
 function requireCurrent(){
  const saved=parseDots(JSON.parse(localStorage.getItem(DOT_KEY)??"[]")).find(row=>row.id===dot.id);
  if(!saved||JSON.stringify(saved)!==JSON.stringify(dot))throw Error("Dot changed");
  if(project&&(dot.agent!==project.agent||goal!==project.goal||project.authorization_to_execute!==false))throw Error("Project proposal changed");
 }
 async function preview(){
  if(lock.current||document.hidden)return;
  lock.current=true;setBusy(true);setReview(null);setPermission(null);setPersistent(false);setError("");setAnswer(null);
  const seq=++epoch.current;
  try{
   requireCurrent();
   const intent=prepareDotHandoff(dot,goal,project?.project_ref);
   const result=await verifyDotReview(intent,await invoke<unknown>("backend_agents",dotPreviewArgs(intent)));
   let matching:DotPermission|null=null,canPersist=false;
   if(!project&&dot.provider==="ollama"&&dot.skill===null){
    try{
     const matches=parseDotPermissions(await invoke<unknown>("backend_agents",dotPermissionsArgs)).filter(p=>matchesDotPermission(intent,result,p));
     matching=matches.find(p=>p.persistent===true)??matches[0]??null;
     canPersist=canPersistDotPermission(await invoke<unknown>("backend_agents",dotPermissionCapabilitiesArgs));
    }catch{/* one-task mode remains available */}
   }
   requireCurrent();
   if(active.current&&seq===epoch.current&&!document.hidden){setReview(result);setPermission(matching);setPersistent(canPersist);}
  }catch{
   if(active.current&&seq===epoch.current)setError("Pré-validação negada, indisponível ou referência alterada. Verifique o Guardian e os perfis.");
  }finally{lock.current=false;if(active.current)setBusy(false);}
 }
 async function dispatch(mode:"task"|"always"|"persistent"|"saved"="task"){
  if(lock.current||document.hidden||!review||dot.provider!=="ollama")return;
  if(project&&mode!=="task"||mode==="saved"&&!permission||mode==="persistent"&&!persistent)return;
  if(mode!=="saved"&&!window.confirm(mode==="persistent"?"Permitir sempre este objetivo textual com o mesmo perfil, especialista e modelo, inclusive após reiniciar? STOP, revogação e mudança de perfil invalidam o consentimento. Cada envio continua manual.":mode==="always"?"Permitir repetir somente este objetivo textual, com o mesmo especialista e modelo, até revogar, STOP ou reiniciar? Cada envio continuará manual.":"Confirmar uma tarefa local com este objetivo, modelo e Skill exatos? O resultado será uma proposta; nenhuma outra ação será autorizada."))return;
  lock.current=true;setBusy(true);setError("");setAnswer(null);
  const seq=++epoch.current,approved=review;
  setReview(null);
  let ticket:ReturnType<typeof beginDotOperation>|undefined;
  try{
   requireCurrent();
   const intent=prepareDotHandoff(dot,goal,project?.project_ref);
   const args=dotDispatchArgs(intent,approved,mode,mode==="saved"?permission??undefined:undefined);
   ticket=beginDotOperation(dot,"working");
   const value=await invoke<unknown>("backend_agents",args);
   const result=verifyDotResult(intent,approved,value);
   requireCurrent();
   finishDotOperation(ticket,"completed");
   if(active.current&&seq===epoch.current&&!document.hidden)setAnswer(result);
  }catch{
   if(ticket)finishDotOperation(ticket,"unconfirmed");
   if(active.current&&seq===epoch.current)setError("Encaminhamento negado, revogado ou interrompido. Consulte as tarefas do especialista antes de tentar novamente.");
  }finally{lock.current=false;if(active.current)setBusy(false);}
 }
 return <section aria-label="Revisão de encaminhamento do Dot">
  <h3>Encaminhar {dot.label}</h3>
  <p>{dot.agent} · {dot.provider} · <code>{dot.model}</code>{dot.skill?" · "+dot.skill:""}</p>
  {project&&<p>Projeto {project.project_ref.project_id} · tarefa {project.project_ref.task_key}. O Dot produzirá proposta separada. O projeto continua sem execução ou aceite automático.</p>}
  <label>Objetivo <textarea maxLength={4000} value={goal} readOnly={!!project} disabled={busy} onChange={e=>{epoch.current++;setGoal(e.target.value);setReview(null);setPermission(null);setPersistent(false);setError("");setAnswer(null);}}/></label>
  <button type="button" disabled={busy||!goal.trim()} onClick={()=>void preview()}>Pré-validar encaminhamento local</button>
  <button type="button" onClick={onClose}>Fechar revisão</button>
  {error&&<p role="alert">{error}</p>}
  {review&&<div role="status">
   <p>Referências, permissões e estimativa de recursos conferidas no instante da revisão. Nenhuma tarefa criada, inferência ou habilidade executada.</p>
   <p>Revisões: especialista {review.agent_revision} · modelo {review.model_revision} · Guardian {review.guardian_epoch}.</p>
   <p>Objetivo SHA-256: <code>{review.goal_sha256}</code></p>
   {dot.provider==="ollama"?<>
    <button type="button" disabled={busy} onClick={()=>void dispatch("task")}>Permitir só nesta tarefa</button>
    {!project&&dot.skill===null&&(permission?
      <button type="button" disabled={busy} onClick={()=>void dispatch("saved")}>Encaminhar com autorização {permission.persistent?"persistente":"da sessão"}</button>:
      <button type="button" disabled={busy} onClick={()=>void dispatch("always")}>Permitir sempre neste escopo (sessão)</button>)}
    {!project&&dot.skill===null&&persistent&&permission?.persistent!==true&&<button type="button" disabled={busy} onClick={()=>void dispatch("persistent")}>Permitir sempre neste escopo</button>}
    <button type="button" disabled={busy} onClick={()=>{setReview(null);setPermission(null);setPersistent(false);}}>Não permitir</button>
    {project?<p>Consentimento exclusivo desta tarefa e deste checkpoint. Mudanças do projeto invalidam o encaminhamento.</p>:<p>Autorizações recorrentes são textuais, sem Skills e revogáveis no Guardian. STOP invalida todas; apenas as persistentes no modo gerenciado sobrevivem ao reinício normal.</p>}
   </>:<p>Execução disponível inicialmente apenas para Ollama.</p>}
  </div>}
  {busy&&<p role="status">Operação local em andamento. Para cancelar uma tarefa iniciada, consulte a fila do especialista ou use o Guardian.</p>}
  {answer&&<article><p>Tarefa {answer.id} concluída · resultado para revisão</p><p>{answer.result}</p></article>}
 </section>;
}
