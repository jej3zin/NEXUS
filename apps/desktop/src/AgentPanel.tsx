import React, {useEffect,useRef,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
export function AgentPanel({model,selection}:{model:string;selection?:{name:string;seq:number}}){
 const [agent,setAgent]=useState("planner");
 const [goal,setGoal]=useState("");
 const [tasks,setTasks]=useState<{id:string;agent:string;goal:string;state:string;result:string|null}[]>([]);
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState("");
 const handled=useRef(0);
 const panel=useRef<HTMLElement>(null);
 useEffect(()=>{if(!selection||busy||handled.current===selection.seq)return;handled.current=selection.seq;setAgent(selection.name);setGoal("");requestAnimationFrame(()=>panel.current?.scrollIntoView({block:"nearest"}));},[selection,busy]);
 useEffect(()=>{void run("list");},[agent]);
 async function run(action:string,task=""){
  setBusy(true);setError("");
  try {
   if(action!=="list"){if(["pause","resume","cancel"].includes(action)&&!window.confirm(action==="pause"?"Pausar tarefa? A execução atual será interrompida com segurança; a retomada não continua o processamento anterior.":action==="resume"?"Recolocar tarefa na fila? A execução exige nova ação explícita.":"Cancelar tarefa?"))return;await invoke("backend_agents",{action,agent,goal:action==="plan"?model:["pause","resume"].includes(action)?"confirmed":goal,task});}
   setTasks(await invoke("backend_agents",{action:"history",agent,goal:"",task:""}));
   if(action==="submit")setGoal("");
  } catch {setError("Operação de agente indisponível.");}
  finally {setBusy(false);}
 }
 return <section ref={panel}><h2>Agentes locais</h2><label>Agente <select disabled={busy} value={agent} onChange={e=>setAgent(e.target.value)}><option value="planner">Planejador</option><option value="archivist">Arquivista</option><option value="reviewer">Revisor</option></select></label><label>Objetivo <textarea maxLength={4000} value={goal} onChange={e=>setGoal(e.target.value)}/></label><button disabled={busy||!goal.trim()} onClick={()=>run("submit")}>Criar tarefa</button><button disabled={busy} onClick={()=>run("list")}>Atualizar</button><p role="alert">{error}</p>{tasks.filter(t=>t.agent===agent).map(t=><article key={t.id}><p>{t.agent} — {t.state}: {t.goal}</p><p>{t.result}</p><button disabled={busy||t.state!=="queued"} onClick={()=>run("run",t.id)}>Plano básico</button><button disabled={busy||!model||t.state!=="queued"} onClick={()=>run("plan",t.id)}>Planejar com IA</button><button disabled={busy||!["queued","running"].includes(t.state)} onClick={()=>run("pause",t.id)}>Pausar</button><button disabled={busy||t.state!=="paused"} onClick={()=>run("resume",t.id)}>Recolocar na fila</button><button disabled={busy||!["queued","running","paused","pausing","stopping"].includes(t.state)} onClick={()=>run("cancel",t.id)}>Cancelar</button></article>)}</section>;
}
