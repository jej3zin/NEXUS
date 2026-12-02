import {useEffect,useRef,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
type Task={id:string;agent:string;goal:string;state:string;result:string|null;created_at?:string};
export function AgentPanel({model,selection,visible=true}:{model:string;selection?:{name:string;seq:number};visible?:boolean}){
 const [agent,setAgent]=useState("planner");
 const [goal,setGoal]=useState("");
 const [tasks,setTasks]=useState<Task[]>([]);
 const [busy,setBusy]=useState(false);
 const [controlBusy,setControlBusy]=useState(false);
 const [error,setError]=useState("");
 const handled=useRef(0),panel=useRef<HTMLElement>(null),alive=useRef(true),readSeq=useRef(0),currentAgent=useRef(agent);
 const execution=useRef(false),control=useRef(false);
 currentAgent.current=agent;
 useEffect(()=>{alive.current=true;return()=>{alive.current=false;readSeq.current++;};},[]);
 useEffect(()=>{if(!selection||busy||controlBusy||handled.current===selection.seq)return;handled.current=selection.seq;setAgent(selection.name);setGoal("");void refresh(selection.name);requestAnimationFrame(()=>panel.current?.scrollIntoView({block:"nearest"}));},[selection,busy,controlBusy]);
 async function refresh(name=agent){
  const seq=++readSeq.current;
  try{const rows=await invoke<Task[]>("backend_agents",{action:"history",agent:name,goal:"",task:""});if(alive.current&&seq===readSeq.current&&currentAgent.current===name)setTasks(rows);}
  catch{if(alive.current&&seq===readSeq.current){setTasks([]);setError("Histórico local indisponível.");}}
 }
 useEffect(()=>{
  if(!visible)return;
  setTasks([]);
  let polling=false;
  async function poll(){
   if(polling||document.hidden)return;
   polling=true;
   try{await refresh(agent);}finally{polling=false;}
  }
  void poll();
  const timer=window.setInterval(poll,1500);
  document.addEventListener("visibilitychange",poll);
  return()=>{clearInterval(timer);document.removeEventListener("visibilitychange",poll);readSeq.current++;};
 },[agent,visible]);
 async function run(action:string,task=""){
  if(execution.current||control.current)return;
  execution.current=true;setBusy(true);setError("");
  try{
   if(action!=="list")await invoke("backend_agents",{action,agent,goal:action==="plan"?model:goal,task});
   if(action==="submit")setGoal("");
  }catch{setError("Operação interrompida, negada ou indisponível. Consulte o estado da tarefa.");}
  finally{execution.current=false;if(alive.current){setBusy(false);void refresh(agent);}}
 }
 async function change(action:"pause"|"resume"|"cancel",task:string){
  if(control.current)return;
  if(!window.confirm(action==="pause"?"Pausar tarefa? O processamento atual será interrompido; a retomada não continua do ponto anterior.":action==="resume"?"Recolocar tarefa na fila? A execução exige nova ação explícita.":"Cancelar tarefa?"))return;
  control.current=true;setControlBusy(true);setError("");
  try{await invoke("backend_agents",{action,agent,goal:"confirmed",task});}
  catch{setError("Não foi possível confirmar a alteração. Consulte o estado real.");}
  finally{control.current=false;if(alive.current){setControlBusy(false);void refresh(agent);}}
 }
 return <section ref={panel}><h2>Tarefas e histórico do especialista</h2><label>Agente <select disabled={busy||controlBusy} value={agent} onChange={e=>setAgent(e.target.value)}><option value="planner">Planejador</option><option value="archivist">Arquivista</option><option value="reviewer">Revisor</option></select></label><label>Objetivo <textarea disabled={busy} maxLength={4000} value={goal} onChange={e=>setGoal(e.target.value)}/></label><button disabled={busy||controlBusy||!goal.trim()} onClick={()=>void run("submit")}>Criar tarefa</button><button onClick={()=>void refresh()}>Atualizar</button><p role="alert">{error}</p>{tasks.filter(t=>t.agent===agent).map(t=><article key={t.id}><p>{t.agent} — {t.state}: {t.goal}</p>{t.created_at&&<small>{new Date(t.created_at).toLocaleString("pt-BR")}</small>}<p>{t.result}</p><button disabled={busy||controlBusy||t.state!=="queued"} onClick={()=>void run("run",t.id)}>Plano básico</button><button disabled={busy||controlBusy||!model||t.state!=="queued"} onClick={()=>void run("plan",t.id)}>Planejar com IA</button><button disabled={controlBusy||!["queued","running"].includes(t.state)} onClick={()=>void change("pause",t.id)}>Pausar</button><button disabled={controlBusy||busy||t.state!=="paused"} onClick={()=>void change("resume",t.id)}>Recolocar na fila</button><button disabled={controlBusy||!["queued","running","paused","pausing","stopping"].includes(t.state)} onClick={()=>void change("cancel",t.id)}>Cancelar</button></article>)}</section>;
}
