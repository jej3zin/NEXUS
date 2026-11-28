import React, {useState} from "react";
import {createRoot} from "react-dom/client";
import {invoke, Channel} from "@tauri-apps/api/core";
import {isHealthy} from "./health";
import "./style.css";
type Chunk = {content?: string; done?: boolean; error?: string};
type Memory = {id:string;content:string;source:string};
function MemoryPanel(){
 const [items,setItems]=useState<Memory[]>([]);
 const [query,setQuery]=useState("");
 const [model,setModel]=useState("");
 const [status,setStatus]=useState("");
 const [busy,setBusy]=useState(false);
 async function run(action:string,value=query){
  setBusy(true);setStatus("");
  try {
   const result=await invoke<unknown>("backend_memory",{action,query:value,model});
   if(Array.isArray(result))setItems(result);
   else if(action==="vault")setStatus("Exportação concluída.");
   else {setItems(await invoke<Memory[]>("backend_memory",{action:"list",query:"",model:""}));if(action==="add")setQuery("");}
  } catch {setStatus("Operação de memória indisponível.");}
  finally {setBusy(false);}
 }
 return <section><h2>Memória local</h2><label>Conteúdo ou busca <textarea value={query} maxLength={16000} onChange={e=>setQuery(e.target.value)}/></label><button disabled={busy||!query.trim()} onClick={()=>run("add")}>Salvar</button><button disabled={busy} onClick={()=>run("list")}>Listar</button><button disabled={busy||!query.trim()||query.length>500} onClick={()=>run("search")}>Buscar texto</button><label>Modelo de embeddings local <input value={model} onChange={e=>setModel(e.target.value)}/></label><button disabled={busy||!model.trim()||!query.trim()||query.length>500} onClick={()=>run("semantic")}>Buscar significado</button><button disabled={busy} onClick={()=>run("vault")}>Exportar para Vault</button><p role="status">{status}</p>{items.map(item=><article key={item.id}><p>{item.content}</p><small>{item.source}</small><button disabled={busy} onClick={()=>{if(window.confirm("Excluir memória do banco? Cópias exportadas permanecem."))run("delete",item.id);}}>Excluir</button></article>)}</section>;
}
function GuardianPanel(){
 const [stopped,setStopped]=useState<boolean|null>(null);
 const [audit,setAudit]=useState<{id:number;timestamp:string;action:string;decision:string}[]>([]);
 const [error,setError]=useState("");
 const [busy,setBusy]=useState(false);
 async function run(action:string){
  setBusy(true);setError("");
  try {
   const status=await invoke<{stopped:boolean}>("backend_guardian",{action});
   setStopped(status.stopped);
   setAudit(await invoke("backend_guardian",{action:"audit"}));
  } catch {setStopped(null);setError("Guardian indisponível.");}
  finally {setBusy(false);}
 }
 return <section><h2>Guardian — Segurança</h2><p role="status">{stopped===null?"Não verificado":stopped?"Bloqueado":"Ativo"}</p><button disabled={busy} onClick={()=>run("status")}>Atualizar</button><button disabled={busy} onClick={()=>run("stop")}>Bloquear operações</button><button disabled={busy||stopped!==true} onClick={()=>{if(window.confirm("Retomar operações permitidas?"))run("resume");}}>Retomar</button><p role="alert">{error}</p><h3>Auditoria recente</h3>{audit.map(a=><p key={a.id}>{a.timestamp} — {a.action}: {a.decision}</p>)}</section>;
}
function AgentPanel({model}:{model:string}){
 const [agent,setAgent]=useState("planner");
 const [goal,setGoal]=useState("");
 const [tasks,setTasks]=useState<{id:string;agent:string;goal:string;state:string;result:string|null}[]>([]);
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState("");
 async function run(action:string,task=""){
  setBusy(true);setError("");
  try {
   if(action!=="list")await invoke("backend_agents",{action,agent,goal:action==="plan"?model:goal,task});
   setTasks(await invoke("backend_agents",{action:"list",agent:"",goal:"",task:""}));
   if(action==="submit")setGoal("");
  } catch {setError("Operação de agente indisponível.");}
  finally {setBusy(false);}
 }
 return <section><h2>Agentes locais</h2><label>Agente <select value={agent} onChange={e=>setAgent(e.target.value)}><option value="planner">Planejador</option><option value="archivist">Arquivista</option><option value="reviewer">Revisor</option></select></label><label>Objetivo <textarea maxLength={4000} value={goal} onChange={e=>setGoal(e.target.value)}/></label><button disabled={busy||!goal.trim()} onClick={()=>run("submit")}>Criar tarefa</button><button disabled={busy} onClick={()=>run("list")}>Atualizar</button><p role="alert">{error}</p>{tasks.map(t=><article key={t.id}><p>{t.agent} — {t.state}: {t.goal}</p><p>{t.result}</p><button disabled={busy||t.state!=="queued"} onClick={()=>run("run",t.id)}>Plano básico</button><button disabled={busy||!model||t.state!=="queued"} onClick={()=>run("plan",t.id)}>Planejar com IA</button><button disabled={busy||!["queued","running"].includes(t.state)} onClick={()=>run("cancel",t.id)}>Cancelar</button></article>)}</section>;
}
function App(){
 const [models,setModels]=useState<string[]>([]);
 const [model,setModel]=useState("");
 const [message,setMessage]=useState("");
 const [answer,setAnswer]=useState("");
 const [error,setError]=useState("");
 const [generating,setGenerating]=useState(false);
 const [loading,setLoading]=useState(false);
 async function refresh(){
  setLoading(true);setError("");
  try {
   const result=await invoke<{models:string[]}>("backend_models");
   if(!Array.isArray(result.models)||!result.models.every(m=>typeof m==="string")) throw Error();
   setModels(result.models);setModel(old=>result.models.includes(old)?old:result.models[0]??"");
  } catch {setError("Ollama ou backend indisponível.");setModels([]);setModel("");}
  finally {setLoading(false);}
 }
 async function send(){
  if(generating||!model||!message.trim())return;
  setGenerating(true);setAnswer("");setError("");
  const channel=new Channel<Chunk>();
  channel.onmessage=chunk=>{
   if(chunk.error)setError("Falha na geração local.");
   if(typeof chunk.content==="string")setAnswer(old=>old+chunk.content);
  };
  try {await invoke("backend_chat",{model,message,onChunk:channel});}
  catch {setError("Geração interrompida ou indisponível.");}
  finally {setGenerating(false);}
 }
 const [status,setStatus]=useState("Não verificado");
 const [busy,setBusy]=useState(false);
 async function check(){
  setBusy(true);
  try {setStatus(isHealthy(await invoke("backend_health"))?"Operacional":"Resposta incompatível");}
  catch {setStatus("Backend indisponível");}
  finally {setBusy(false);}
 }
 return <main><small>NEXUS / INTELLIGENCE</small><h1>Central de controle</h1><section><h2>Backend local</h2><p role="status">{status}</p><button disabled={busy} onClick={check}>{busy?"Verificando…":"Verificar conexão"}</button></section><section><h2>Chat local</h2><button disabled={loading||generating} onClick={refresh}>Buscar modelos</button><label>Modelo <select value={model} disabled={generating||loading} onChange={e=>setModel(e.target.value)}><option value="" disabled>Selecione um modelo</option>{models.map(m=><option key={m} value={m}>{m}</option>)}</select></label><label>Mensagem <textarea value={message} maxLength={16000} disabled={generating} onChange={e=>setMessage(e.target.value)}/></label><button disabled={generating||!model||!message.trim()} onClick={send}>{generating?"Gerando…":"Enviar"}</button><p role="alert">{error}</p><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{answer}</pre></section><AgentPanel model={model}/><GuardianPanel/><MemoryPanel/><p>Intelligence experimental · Nenhuma ferramenta de execução habilitada.</p></main>;
}
createRoot(document.getElementById("root")!).render(<App/>);
