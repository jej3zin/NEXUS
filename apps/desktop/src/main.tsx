import {LinuxDiagnosticsPanel} from "./LinuxDiagnosticsPanel";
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
type Proposal = {id:string;kind:string;content:string;source:string;confidence:number;state:string;review_note:string|null;related?:Memory[]};
function LearningPanel(){
 const [items,setItems]=useState<Proposal[]>([]);
 const [kind,setKind]=useState("feedback");
 const [content,setContent]=useState("");
 const [source,setSource]=useState("user");
 const [confidence,setConfidence]=useState("0.5");
 const [note,setNote]=useState("");
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState("");
 async function run(action:string,item="",decision=""){
  setBusy(true);setError("");
  try{
   if(action!=="list")await invoke("backend_learning",{action,item,payload:action==="propose"?{kind,content,source,confidence:Number(confidence)}:{decision,note}});
   setItems(await invoke<Proposal[]>("backend_learning",{action:"list",item:"",payload:{}}));
   if(action==="propose")setContent("");
   if(action==="review")setNote("");
  }catch{setError("Operação de aprendizado indisponível.");}
  finally{setBusy(false);}
 }
 return <section><h2>Aprendizado supervisionado</h2><label>Tipo <select value={kind} onChange={e=>setKind(e.target.value)}>{["feedback","correction","experience","knowledge"].map(k=><option key={k}>{k}</option>)}</select></label><label>Conteúdo <textarea maxLength={16000} value={content} onChange={e=>setContent(e.target.value)}/></label><label>Fonte <input maxLength={500} value={source} onChange={e=>setSource(e.target.value)}/></label><label>Confiança declarada (0–1) <input type="number" min="0" max="1" step="0.1" value={confidence} onChange={e=>setConfidence(e.target.value)}/></label><button disabled={busy||!content.trim()||!source.trim()||!confidence.trim()||Number(confidence)<0||Number(confidence)>1} onClick={()=>run("propose")}>Propor aprendizado</button><button disabled={busy} onClick={()=>run("list")}>Atualizar</button><label>Justificativa da revisão <textarea maxLength={2000} value={note} onChange={e=>setNote(e.target.value)}/></label><p role="alert">{error}</p>{items.map(p=><article key={p.id}><p>{p.kind} — {p.state} — {p.confidence}</p><p>{p.content}</p><small>{p.source}</small>{p.related?.map(m=><p key={m.id}>Memória relacionada (revisar): {m.content}</p>)}<p>{p.review_note}</p><button disabled={busy||p.state!=="pending"||!note.trim()} onClick={()=>{if(window.confirm("Aprovar e adicionar à memória sem substituir registros existentes?"))run("review",p.id,"approved");}}>Aprovar</button><button disabled={busy||p.state!=="pending"||!note.trim()} onClick={()=>run("review",p.id,"rejected")}>Rejeitar</button></article>)}</section>;
}
type Resources = {cpu:{logical:number|null;load:number[]|null};ram:{total:number;available:number}|null;disk:{total:number;free:number};gpu:{name:string;total_mib:number;used_mib:number;utilization:number}[]};
function ResourcesPanel(){
 const [data,setData]=useState<Resources|null>(null);
 const [error,setError]=useState("");
 React.useEffect(()=>{
  let active=true, busy=false;
  async function refresh(){
   if(busy)return;
   busy=true;
   try{const value=await invoke<Resources>("backend_resources");if(active){setData(value);setError("");}}
   catch{if(active){setData(null);setError("Monitoramento indisponível.");}}
   finally{busy=false;}
  }
  void refresh();
  const timer=setInterval(refresh,5000);
  return ()=>{active=false;clearInterval(timer);};
 },[]);
 const gib=(n:number)=>(n/1073741824).toFixed(1);
 return <section><h2>Recursos locais</h2><p role="status">{error||(!data?"Consultando…":"Atualização a cada 5 segundos")}</p>{data&&<><p>CPU: {data.cpu.logical??"?"} núcleos lógicos · carga: {data.cpu.load?.map(n=>n.toFixed(2)).join(" / ")??"indisponível"}</p><p>RAM disponível: {data.ram?gib(data.ram.available)+" / "+gib(data.ram.total)+" GiB":"indisponível"}</p><p>Disco livre: {gib(data.disk.free)} / {gib(data.disk.total)} GiB</p>{data.gpu.length===0?<p>GPU NVIDIA não detectada ou indisponível.</p>:data.gpu.map((g,i)=><p key={i}>{g.name}: {g.used_mib} / {g.total_mib} MiB VRAM · {g.utilization}% GPU</p>)}</>}</section>;
}
function IntegrationPanel(){
 const [items,setItems]=useState<{id:string;version:string;protocol:string;enabled:boolean}[]>([]);
 const [query,setQuery]=useState("");
 const [result,setResult]=useState("");
 const [busy,setBusy]=useState(false);
 async function run(action:string,enabled=false){
  setBusy(true);setResult("");
  try{
   if(action!=="list"){const data=await invoke("backend_integrations",{action,enabled,query});if(action==="invoke"||action==="github")setResult(JSON.stringify(data,null,2));}
   setItems(await invoke<typeof items>("backend_integrations",{action:"list",enabled:false,query:""}));
  }catch{setResult("Integração indisponível ou não autorizada.");}
  finally{setBusy(false);}
 }
 return <section><h2>Integrações</h2><button disabled={busy} onClick={()=>run("list")}>Atualizar plugins</button>{items.map(p=><article key={p.id}><p>{p.id} · {p.version} · {p.protocol} · {p.enabled?"Ativo":"Desativado"}</p>{p.id==="memory-search"&&<button disabled={busy} onClick={()=>{if(p.enabled||window.confirm("Ativar pesquisa local de memória?"))run("toggle",!p.enabled);}}>{p.enabled?"Desativar":"Ativar"}</button>}</article>)}<label>Consulta <input value={query} maxLength={200} onChange={e=>setQuery(e.target.value)}/></label><button disabled={busy||!query.trim()||!items.some(p=>p.id==="memory-search"&&p.enabled)} onClick={()=>run("invoke")}>Pesquisar com plugin</button><button disabled={busy} onClick={()=>{if(window.confirm("Permitir uma consulta HTTPS à API pública do GitHub?"))run("github",true);}}>Consultar GitHub</button><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{result}</pre></section>;
}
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
 return <main><small>NEXUS / INTELLIGENCE</small><h1>Central de controle</h1><section><h2>Backend local</h2><p role="status">{status}</p><button disabled={busy} onClick={check}>{busy?"Verificando…":"Verificar conexão"}</button></section><section><h2>Chat local</h2><button disabled={loading||generating} onClick={refresh}>Buscar modelos</button><label>Modelo <select value={model} disabled={generating||loading} onChange={e=>setModel(e.target.value)}><option value="" disabled>Selecione um modelo</option>{models.map(m=><option key={m} value={m}>{m}</option>)}</select></label><button disabled={generating} onClick={clearChat}>Nova conversa</button>{history.map((turn,index)=><article key={index}><p><strong>Você:</strong> {turn.user}</p><p><strong>NEXUS:</strong> {turn.assistant}</p></article>)}<p>Contexto da sessão: até três turnos anteriores, com até 1.000 caracteres por mensagem.</p><label><input type="checkbox" checked={useMemory} disabled={generating} onChange={e=>setUseMemory(e.target.checked)}/>Buscar memória local para a próxima resposta</label>{useMemory&&<label>Buscar trechos de memória <input value={memoryQuery} maxLength={500} disabled={generating} onChange={e=>setMemoryQuery(e.target.value)}/></label>}{excerpts.length>0&&<details><summary>Trechos usados na última resposta ({excerpts.length})</summary><ul>{excerpts.map(item=><li key={item.id}>{item.text}</li>)}</ul></details>}<label>Mensagem <textarea value={message} maxLength={16000} disabled={generating} onChange={e=>setMessage(e.target.value)}/></label><button disabled={generating||!model||!message.trim()||(useMemory&&!memoryQuery.trim())} onClick={send}>{generating?"Gerando…":"Enviar"}</button><p role="alert">{error}</p><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{answer}</pre></section><ModelRouterPanel/><AgentPanel model={model}/><GuardianPanel/><MemoryPanel/><AdvancedMemoryPanel/><LearningPanel/><ResearchPanel/><SkillsPanel/><ProjectsPanel/><CognitionPanel/><MetacognitionPanel/><ResourcesPanel/><LinuxDiagnosticsPanel/><IntegrationPanel/><p>Intelligence experimental · Nenhuma ferramenta de execução habilitada.</p></main>;
}
createRoot(document.getElementById("root")!).render(<App/>);
