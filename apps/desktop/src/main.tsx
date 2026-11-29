import {MemoryPanel} from "./MemoryPanel";
import {GuardianPanel} from "./GuardianPanel";
import {AgentPanel} from "./AgentPanel";
import {LearningPanel} from "./LearningPanel";
import {ResourcesPanel} from "./ResourcesPanel";
import {IntegrationPanel} from "./IntegrationPanel";
import {ModelRouterPanel} from "./ModelRouterPanel";
import {AdvancedMemoryPanel} from "./AdvancedMemoryPanel";
import React, {useState} from "react";
import {createRoot} from "react-dom/client";
import {invoke, Channel} from "@tauri-apps/api/core";
import {isHealthy} from "./health";
import {ResearchPanel} from "./ResearchPanel";
import {SkillsPanel} from "./SkillsPanel";
import {ProjectsPanel} from "./ProjectsPanel";
import {CognitionPanel} from "./CognitionPanel";
import {MetacognitionPanel} from "./MetacognitionPanel";
import "./style.css";
type ChatTurn = {user: string; assistant: string};
type MemoryExcerpt = {id: string; text: string};
type Chunk = {content?: string; done?: boolean; error?: string; reason?: string; memory_excerpts?: MemoryExcerpt[]};
function App(){
 const [models,setModels]=useState<string[]>([]);
 const [model,setModel]=useState("");
 const [message,setMessage]=useState("");
 const [answer,setAnswer]=useState("");
 const [history,setHistory]=useState<ChatTurn[]>([]);
 const [useMemory,setUseMemory]=useState(false);
 const [memoryQuery,setMemoryQuery]=useState("");
 const [excerpts,setExcerpts]=useState<MemoryExcerpt[]>([]);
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
  if(generating||!model||!message.trim()||(useMemory&&!memoryQuery.trim()))return;
  const user=message;
  setMessage("");setGenerating(true);setAnswer("");setError("");setExcerpts([]);
  let reply="";
  const channel=new Channel<Chunk>();
  channel.onmessage=chunk=>{
   if(chunk.memory_excerpts)setExcerpts(chunk.memory_excerpts);
   if(chunk.reason==="guardian_stop")setError("Geração interrompida pelo Guardian.");
   else if(chunk.error)setError("Falha na geração local.");
   if(chunk.error)setMessage(user);
   if(typeof chunk.content==="string"){
    reply+=chunk.content;
    setAnswer(reply);
   }
   if(chunk.done&&!chunk.error&&reply.trim()){
    setHistory(previous=>[...previous,{user,assistant:reply}].slice(-3));
    setAnswer("");
   }
  };
  try {
   await invoke("backend_chat",{
    model,message:user,onChunk:channel,
    history:history.map(turn=>({user:turn.user.slice(-1000),assistant:turn.assistant.slice(-1000)})),
    memoryQuery:useMemory?memoryQuery.trim():null,
   });
  } catch {setMessage(user);setError("Geração interrompida ou indisponível.");}
  finally {setGenerating(false);}
 }
 function clearChat(){
  setHistory([]);setExcerpts([]);setMessage("");setAnswer("");setError("");setMemoryQuery("");
 }
 const [status,setStatus]=useState("Não verificado");
 const [busy,setBusy]=useState(false);
 async function check(){
  setBusy(true);
  try {setStatus(isHealthy(await invoke("backend_health"))?"Operacional":"Resposta incompatível");}
  catch {setStatus("Backend indisponível");}
  finally {setBusy(false);}
 }
 return <main><small>NEXUS / INTELLIGENCE</small><h1>Central de controle</h1><section><h2>Backend local</h2><p role="status">{status}</p><button disabled={busy} onClick={check}>{busy?"Verificando…":"Verificar conexão"}</button></section><section><h2>Chat local</h2><button disabled={loading||generating} onClick={refresh}>Buscar modelos</button><label>Modelo <select value={model} disabled={generating||loading} onChange={e=>setModel(e.target.value)}><option value="" disabled>Selecione um modelo</option>{models.map(m=><option key={m} value={m}>{m}</option>)}</select></label><button disabled={generating} onClick={clearChat}>Nova conversa</button>{history.map((turn,index)=><article key={index}><p><strong>Você:</strong> {turn.user}</p><p><strong>NEXUS:</strong> {turn.assistant}</p></article>)}<p>Contexto da sessão: até três turnos anteriores, com até 1.000 caracteres por mensagem.</p><label><input type="checkbox" checked={useMemory} disabled={generating} onChange={e=>setUseMemory(e.target.checked)}/>Buscar memória local para a próxima resposta</label>{useMemory&&<label>Buscar trechos de memória <input value={memoryQuery} maxLength={500} disabled={generating} onChange={e=>setMemoryQuery(e.target.value)}/></label>}{excerpts.length>0&&<details><summary>Trechos usados na última resposta ({excerpts.length})</summary><ul>{excerpts.map(item=><li key={item.id}>{item.text}</li>)}</ul></details>}<label>Mensagem <textarea value={message} maxLength={16000} disabled={generating} onChange={e=>setMessage(e.target.value)}/></label><button disabled={generating||!model||!message.trim()||(useMemory&&!memoryQuery.trim())} onClick={send}>{generating?"Gerando…":"Enviar"}</button><p role="alert">{error}</p><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{answer}</pre></section><ModelRouterPanel/><AgentPanel model={model}/><GuardianPanel/><MemoryPanel/><AdvancedMemoryPanel/><LearningPanel/><ResearchPanel/><SkillsPanel/><ProjectsPanel/><CognitionPanel/><MetacognitionPanel/><ResourcesPanel/><IntegrationPanel/><p>Intelligence experimental · Nenhuma ferramenta de execução habilitada.</p></main>;
}
createRoot(document.getElementById("root")!).render(<App/>);
