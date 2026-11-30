import {useEffect,useRef,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
type Turn={user:string;assistant:string};
type Task={id:string;agent:string;state:string;result:string|null};
type Consultation={id?:string;cancel:boolean;question:string};
export function SpecialistConversation({agent,label,model,enabled}:{agent:string;label:string;model:string;enabled:boolean}){
 const [turns,setTurns]=useState<Turn[]>([]);
 const [question,setQuestion]=useState("");
 const [status,setStatus]=useState("");
 const [busy,setBusy]=useState(false);
 const [taskId,setTaskId]=useState<string|null>(null);
 const job=useRef<Consultation|null>(null);
 useEffect(()=>()=>{const current=job.current;if(current){current.cancel=true;if(current.id)void invoke("backend_agents",{action:"cancel",agent,goal:"",task:current.id}).catch(()=>{});}},[agent]);
 async function cancel(){
  const current=job.current;
  if(!current||current.cancel)return;
  current.cancel=true;setStatus("Solicitando interrupção…");
  if(current.id)try{await invoke("backend_agents",{action:"cancel",agent,goal:"",task:current.id});}
  catch{if(job.current===current){current.cancel=false;setStatus("Interrupção não confirmada. Consulte o histórico de tarefas.");}}
 }
 async function send(){
  const text=question.trim();if(!enabled||!model||!text||job.current)return;
  const current:Consultation={cancel:false,question:text};job.current=current;setBusy(true);setStatus("Consultando especialista local…");
  let submitted=false;
  try{
   const task=await invoke<Task>("backend_agents",{action:"submit",agent,goal:text,task:""});
   if(task.agent!==agent||task.state!=="queued")throw Error("Invalid task");
   current.id=task.id;setTaskId(task.id);submitted=true;
   if(current.cancel){await invoke("backend_agents",{action:"cancel",agent,goal:"",task:task.id});setStatus("Consulta cancelada.");return;}
   const result=await invoke<Task>("backend_specialist_consult",{task:task.id,payload:{model,conversation:true,confirmed:true,history:turns.slice(-3).map(t=>({user:t.user.slice(0,1000),assistant:t.assistant.slice(0,1000)}))}});
   if(result.id!==task.id||result.agent!==agent||result.state!=="completed"||typeof result.result!=="string"||!result.result.trim())throw Error("Incomplete consultation");
   if(current.cancel){setStatus("Consulta interrompida; verifique o estado final no histórico.");return;}
   setTurns(old=>[...old,{user:text,assistant:result.result!}].slice(-30));setQuestion("");setStatus("Resposta local concluída.");
  }catch{setStatus(current.cancel?"Interrupção solicitada; consulte o histórico para confirmar.":submitted?"Consulta não concluída. Consulte a tarefa criada no histórico antes de repetir.":"Consulta indisponível; verifique o especialista e Guardian.");}
  finally{if(job.current===current){job.current=null;setBusy(false);}}
 }
 return <section className="specialist-conversation"><h4>Conversar com NEXUS · {label}</h4><p>Consulta local através da especialização, com o mesmo Guardian e perfil de execução. Cada envio cria uma tarefa registrada; apenas os três últimos turnos desta sessão são enviados como contexto limitado. Não é memória permanente. Fechar o painel solicita interrupção da consulta em andamento.</p>
 {!model&&<p>Selecione um modelo local no controlador principal.</p>}
 {!enabled&&<p>Especialista indisponível ou desabilitado.</p>}
 <div aria-label="Conversa do especialista">{turns.map((t,i)=><article key={i}><strong>Você</strong><p>{t.user}</p><strong>NEXUS · {label}</strong><p style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{t.assistant}</p></article>)}</div>
 <form onSubmit={e=>{e.preventDefault();void send();}}><label>Mensagem<textarea disabled={busy} maxLength={4000} value={question} onChange={e=>setQuestion(e.target.value)}/></label><button disabled={busy||!enabled||!model||!question.trim()}>Enviar consulta</button></form>
 <button disabled={!busy} onClick={()=>void cancel()}>Solicitar interrupção</button><button disabled={busy||!turns.length} onClick={()=>{if(window.confirm("Limpar apenas o contexto desta sessão? O histórico de tarefas local permanece."))setTurns([]);}}>Limpar contexto da sessão</button>
 <p role="status">{status}</p>{taskId&&<small>Última tarefa: {taskId}</small>}</section>;
}
