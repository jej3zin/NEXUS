import React, {useState} from "react";
import {invoke} from "@tauri-apps/api/core";
export function AgentPanel({model}:{model:string}){
 const [agent,setAgent]=useState("planner");
 const [autoModel,setAutoModel]=useState(false);
 const [autoProvider,setAutoProvider]=useState("ollama");
 const [goal,setGoal]=useState("");
 const [tasks,setTasks]=useState<{id:string;agent:string;goal:string;state:string;result:string|null}[]>([]);
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState("");
 async function run(action:string,task=""){
  setBusy(true);setError("");
  try {
   if(action!=="list")await invoke("backend_agents",{action,agent,goal:action==="plan"?(autoModel?"":model):goal,task,provider:action==="plan"&&autoModel?autoProvider:"ollama"});
   setTasks(await invoke("backend_agents",{action:"list",agent:"",goal:"",task:""}));
   if(action==="submit")setGoal("");
  } catch {setError("Operação de agente indisponível.");}
  finally {setBusy(false);}
 }
 return <section><h2>Agentes locais</h2><label><input type="checkbox" checked={autoModel} disabled={busy} onChange={e=>setAutoModel(e.target.checked)}/>Selecionar modelo revisado automaticamente</label>{autoModel&&<label>Provedor local <select disabled={busy} value={autoProvider} onChange={e=>setAutoProvider(e.target.value)}><option value="ollama">Ollama</option><option value="llamacpp">llama.cpp</option><option value="localai">LocalAI</option></select></label>}<label>Agente <select value={agent} onChange={e=>setAgent(e.target.value)}><option value="planner">Planejador</option><option value="archivist">Arquivista</option><option value="reviewer">Revisor</option></select></label><label>Objetivo <textarea maxLength={4000} value={goal} onChange={e=>setGoal(e.target.value)}/></label><button disabled={busy||!goal.trim()} onClick={()=>run("submit")}>Criar tarefa</button><button disabled={busy} onClick={()=>run("list")}>Atualizar</button><p role="alert">{error}</p>{tasks.map(t=><article key={t.id}><p>{t.agent} — {t.state}: {t.goal}</p><p>{t.result}</p><button disabled={busy||t.state!=="queued"} onClick={()=>run("run",t.id)}>Plano básico</button><button disabled={busy||(!autoModel&&!model)||t.state!=="queued"} onClick={()=>run("plan",t.id)}>Planejar com IA</button><button disabled={busy||!["queued","running"].includes(t.state)} onClick={()=>run("cancel",t.id)}>Cancelar</button></article>)}</section>;
}
