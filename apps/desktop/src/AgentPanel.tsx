import {DelegationHistory} from "./DelegationHistory";
import {useEffect,useRef,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {SpectralFigure} from "./SpectralViews";
type Task={id:string;agent:string;goal:string;state:string;result:string|null;created_at?:string;dot?:{provider:string;model:string;skill:string|null;goal_sha256:string;project_ref?:import("./dotHandoff").ProjectDotRef}};
const taskStates: Record<string, string> = {
 queued:"Na fila", running:"Executando", stopping:"Interrompendo", pausing:"Pausando",
 interrupted:"Interrompida", paused:"Pausada", completed:"Concluída", failed:"Falha", cancelled:"Cancelada",
};
const filters = [
 {label:"Todas", states:[]}, {label:"Executando", states:["running","stopping","pausing"]},
 {label:"Pendentes", states:["queued","paused"]}, {label:"Concluídas", states:["completed"]},
 {label:"Falhas e canceladas", states:["failed","cancelled","interrupted"]},
];
export function AgentPanel({model,selection,visible=true}:{model:string;selection?:{name:string;seq:number};visible?:boolean}){
 const [agent,setAgent]=useState("planner");
 const [autoModel,setAutoModel]=useState(false);
 const [autoProvider,setAutoProvider]=useState("ollama");
 const [goal,setGoal]=useState("");
 const [tasks,setTasks]=useState<Task[]>([]);
 const [filter,setFilter]=useState(0);
 const [selectedTask,setSelectedTask]=useState("");
 const [busy,setBusy]=useState(false);
 const [controlBusy,setControlBusy]=useState(false);
 const [error,setError]=useState("");
 const handled=useRef(0),panel=useRef<HTMLElement>(null),alive=useRef(true),readSeq=useRef(0),currentAgent=useRef(agent);
 const execution=useRef(false),control=useRef(false);
 currentAgent.current=agent;
 useEffect(()=>{alive.current=true;return()=>{alive.current=false;readSeq.current++;};},[]);
 useEffect(()=>{
  if(!visible||!selection||busy||controlBusy||handled.current===selection.seq)return;
  handled.current=selection.seq;
  selectAgent(selection.name);
  setGoal("");
  if(selection.name===agent)void refresh();
  requestAnimationFrame(()=>panel.current?.scrollIntoView({block:"nearest"}));
 },[selection,busy,controlBusy,visible,agent]);
 function selectAgent(name:string){
  readSeq.current++;
  setSelectedTask("");
  setAgent(name);
 }
 async function refresh(name=agent){
  const seq=++readSeq.current;
  try{
   const rows=await invoke<Task[]>("backend_agents",{action:"history",agent:name,goal:"",task:""});
   if(!alive.current||seq!==readSeq.current||currentAgent.current!==name)return;
   setTasks(rows);
   setSelectedTask(id=>rows.some(row=>row.id===id&&row.agent===name)?id:"");
  }
  catch{if(alive.current&&seq===readSeq.current){setTasks([]);setSelectedTask("");setError("Histórico local indisponível.");}}
 }
 useEffect(()=>{
  if(!visible){setSelectedTask("");return;}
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
  if(action==="plan"&&autoModel&&!window.confirm(`Selecionar e executar modelo revisado em ${autoProvider}?`))return;
  execution.current=true;setBusy(true);setError("");
  try{
   if(action!=="list")await invoke("backend_agents",{action,agent,goal:action==="plan"?(autoModel?"":model):goal,task,provider:action==="plan"&&autoModel?autoProvider:"ollama",confirmed:action==="plan"&&autoModel});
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
 const agentTasks=tasks.filter(task=>task.agent===agent);
 const filtered=agentTasks.filter(task=>filter===0||filters[filter].states.includes(task.state));
 const selected=filtered.find(task=>task.id===selectedTask);
 return <section ref={panel}>
  <h2>Tarefas do especialista</h2>
  <label><input type="checkbox" checked={autoModel} disabled={busy} onChange={e=>setAutoModel(e.target.checked)}/>Selecionar modelo revisado automaticamente</label>{autoModel&&<label>Provedor local <select disabled={busy} value={autoProvider} onChange={e=>setAutoProvider(e.target.value)}><option value="ollama">Ollama</option><option value="llamacpp">llama.cpp</option><option value="localai">LocalAI</option></select></label>}<label>Agente <select disabled={busy||controlBusy} value={agent} onChange={e=>selectAgent(e.target.value)}>
    <option value="planner">Planejador</option><option value="archivist">Arquivista</option><option value="reviewer">Revisor</option>
  </select></label>
  <label>Objetivo <textarea disabled={busy} maxLength={4000} value={goal} onChange={e=>setGoal(e.target.value)}/></label>
  <button disabled={busy||controlBusy||!goal.trim()} onClick={()=>void run("submit")}>Criar tarefa</button>
  <button onClick={()=>void refresh()}>Atualizar</button>
  {error&&<p role="alert">{error}</p>}
  <div className="task-filter" role="group" aria-label="Estado das tarefas">
   {filters.map(({label,states},index)=><button key={label} type="button" aria-pressed={filter===index}
     onClick={()=>setFilter(index)}>{label} ({agentTasks.filter(task=>index===0||states.includes(task.state)).length})</button>)}
  </div>
  <div className="task-orbit" role="group" aria-label="Mapa orbital de tarefas">
   <SpectralFigure kind="orbit"/>
   {filtered.slice(0,8).map((task,index)=>{
    const angle=index*2*Math.PI/Math.min(filtered.length,8)-Math.PI/2;
    return <button key={task.id} type="button" data-task-state={task.state}
      aria-label={`${taskStates[task.state]??task.state} · ${task.goal}`} title={task.goal}
      aria-pressed={task.id===selected?.id} style={{left:`${50+35*Math.cos(angle)}%`,top:`${50+35*Math.sin(angle)}%`}}
      onClick={()=>setSelectedTask(task.id)}>{index+1}</button>;
   })}
  </div>
  {filtered.length ? <ol className="task-list">{filtered.map(task=><li key={task.id}>
    <button type="button" aria-pressed={selected?.id===task.id} onClick={()=>setSelectedTask(task.id)}>
      {taskStates[task.state]??task.state} · {task.goal}
    </button>
  </li>)}</ol> : <p>Nenhuma tarefa para os filtros selecionados.</p>}
  {selected&&<article className="timeline-record">
   <h3>{selected.goal}</h3>
   <p>{taskStates[selected.state]??selected.state}</p>
   {selected.created_at&&<time dateTime={selected.created_at}>{new Date(selected.created_at).toLocaleString("pt-BR")}</time>}
   {selected.dot&&<p>Dot · {selected.dot.provider} · <code>{selected.dot.model}</code>{selected.dot.skill?" · "+selected.dot.skill:""} · revisão necessária para nova execução.</p>}
   {visible&&!controlBusy&&selected.dot?.project_ref&&<DelegationHistory scope={{kind:"dot",project:selected.dot.project_ref.project_id,
     task:selected.dot.project_ref.task_key,checkpoint:selected.dot.project_ref.checkpoint,execution:selected.id,agent:selected.agent,state:selected.state}}/>}
   {selected.result&&<p>{selected.result}</p>}
   <div>
    <button disabled={!!selected.dot||busy||controlBusy||selected.state!=="queued"} onClick={()=>void run("run",selected.id)}>Plano básico</button>
    <button disabled={!!selected.dot||busy||controlBusy||(!autoModel&&!model)||selected.state!=="queued"} onClick={()=>void run("plan",selected.id)}>Planejar com IA</button>
    <button disabled={!!selected.dot||controlBusy||!["queued","running"].includes(selected.state)} onClick={()=>void change("pause",selected.id)}>Pausar</button>
    <button disabled={!!selected.dot||controlBusy||busy||selected.state!=="paused"} onClick={()=>void change("resume",selected.id)}>Recolocar na fila</button>
    <button disabled={controlBusy||!["queued","running","paused","pausing","stopping"].includes(selected.state)}
      onClick={()=>void change("cancel",selected.id)}>Cancelar</button>
   </div>
  </article>}
 </section>;
}
