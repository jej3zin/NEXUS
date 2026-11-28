import React, {useState} from "react";
import {createRoot} from "react-dom/client";
import {invoke, Channel} from "@tauri-apps/api/core";
import {isHealthy} from "./health";
import "./style.css";
type Chunk = {content?: string; done?: boolean; error?: string};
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
 return <main><small>NEXUS / INTELLIGENCE</small><h1>Central de controle</h1><section><h2>Backend local</h2><p role="status">{status}</p><button disabled={busy} onClick={check}>{busy?"Verificando…":"Verificar conexão"}</button></section><section><h2>Chat local</h2><button disabled={loading||generating} onClick={refresh}>Buscar modelos</button><label>Modelo <select value={model} disabled={generating||loading} onChange={e=>setModel(e.target.value)}><option value="" disabled>Selecione um modelo</option>{models.map(m=><option key={m} value={m}>{m}</option>)}</select></label><label>Mensagem <textarea value={message} maxLength={16000} disabled={generating} onChange={e=>setMessage(e.target.value)}/></label><button disabled={generating||!model||!message.trim()} onClick={send}>{generating?"Gerando…":"Enviar"}</button><p role="alert">{error}</p><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{answer}</pre></section><p>Intelligence experimental · Nenhuma ferramenta de execução habilitada.</p></main>;
}
createRoot(document.getElementById("root")!).render(<App/>);
