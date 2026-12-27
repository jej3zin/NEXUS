import {useEffect,useRef,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {DotHandoffReview} from "./DotHandoffReview";
import {DOT_KEY,DOT_LIMIT,dotStatus,parseCapabilityCatalog,parseDot,parseDots,type AgentName,type CapabilityCatalog,type Dot,type Provider} from "./unifiedCapabilities";

const labels:Record<AgentName,string>={planner:"Planejador",archivist:"Arquivista",reviewer:"Revisor",developer:"Developer"};
function saved():{dots:Dot[];error:boolean}{
 try{return {dots:parseDots(JSON.parse(localStorage.getItem(DOT_KEY)??"[]")),error:false};}
 catch{return {dots:[],error:true};}
}
export function UnifiedCapabilitiesPanel({onModels,onSkills,onAgent}:{onModels:()=>void;onSkills:()=>void;onAgent:(agent:AgentName)=>void}){
 const [initial]=useState(saved),[dots,setDots]=useState(initial.dots);
 const [provider,setProvider]=useState<Provider>("ollama");
 const [catalog,setCatalog]=useState<CapabilityCatalog|null>(null);
 const [label,setLabel]=useState(""),[agent,setAgent]=useState<AgentName>("planner"),[model,setModel]=useState(""),[skill,setSkill]=useState("");
 const [handoff,setHandoff]=useState<Dot|null>(null);
 const [busy,setBusy]=useState(false),[error,setError]=useState("");
 const active=useRef(true),lock=useRef(false),epoch=useRef(0);
 useEffect(()=>{
  active.current=true;
  const hide=()=>{if(document.hidden){epoch.current++;setCatalog(null);setHandoff(null);}};
  document.addEventListener("visibilitychange",hide);
  return()=>{active.current=false;epoch.current++;document.removeEventListener("visibilitychange",hide);};
 },[]);
 async function refresh(){
  if(lock.current||document.hidden)return;
  lock.current=true;setBusy(true);setCatalog(null);setHandoff(null);setError("");
  const seq=++epoch.current;
  try{
   // Read sequentially: each endpoint independently checks Guardian. Do not
   // fan out competing SQLite access or release the UI lock before reads end.
   const availability=await invoke<unknown>("backend_agent_controls",{kind:"",name:"",enabled:null});
   if(!active.current||seq!==epoch.current||document.hidden)return;
   const models=await invoke<unknown>("backend_model_router",{action:"catalog",payload:{provider}});
   if(!active.current||seq!==epoch.current||document.hidden)return;
   const skills=await invoke<unknown>("backend_skills",{action:"list",slug:"",version:0,payload:{}});
   const current=parseCapabilityCatalog(availability,models,skills,provider);
   if(active.current&&seq===epoch.current&&!document.hidden)setCatalog(current);
  }catch{if(active.current&&seq===epoch.current)setError("Catálogo incompleto, inválido ou acesso negado. Encaminhamento bloqueado até nova consulta válida.")}
  finally{lock.current=false;if(active.current)setBusy(false);}
 }
 function persist(next:Dot[]){
  // Never overwrite invalid or externally modified preferences.
  if(initial.error)return;
  try{
   const current=parseDots(JSON.parse(localStorage.getItem(DOT_KEY)??"[]"));
   if(JSON.stringify(current)!==JSON.stringify(dots))throw Error("Changed dots");
   localStorage.setItem(DOT_KEY,JSON.stringify(parseDots(next)));setDots(next);setHandoff(null);setError("");
  }catch{setError("Preferências não gravadas: armazenamento indisponível ou alterado. Reabra o painel.");}
 }
 const selectedModel=catalog?.models.find(row=>row.id===model);
 const selectedSkill=!skill||catalog?.skills.some(row=>row.id===skill);
 const canSave=!!catalog&&!!label.trim()&&label.length<=80&&!!selectedModel&&selectedSkill&&dots.length<DOT_LIMIT&&!initial.error;
 function create(){
  if(!canSave||!catalog)return;
  const dot=parseDot({id:crypto.randomUUID(),label:label.trim(),agent,provider,model,skill:skill||null});
  persist([dot,...dots]);
 }
 return <section aria-label="Catálogo cognitivo unificado">
  <h2>Capacidades e Dots</h2>
  <p>Especialistas, modelos locais e habilidades existentes. Dot é uma referência local, não um agente em execução nem uma autorização.</p>
  <label>Provedor do catálogo <select aria-label="Provedor do catálogo unificado" disabled={busy} value={provider} onChange={e=>{epoch.current++;setProvider(e.target.value as Provider);setCatalog(null);setHandoff(null);setModel("");setSkill("");setError("");}}><option value="ollama">Ollama</option><option value="llamacpp">llama.cpp</option><option value="localai">LocalAI</option></select></label>
  <button type="button" disabled={busy} onClick={()=>void refresh()}>Consultar catálogos</button>
  <button type="button" onClick={onModels}>Configurar modelos</button><button type="button" onClick={onSkills}>Gerenciar habilidades</button>
  {error&&<p role="alert">{error}</p>}
  {initial.error&&<p role="alert">Referências locais inválidas ou inacessíveis. Nenhuma substituição será feita.</p>}
  {catalog&&<>
   <p role="status">Consulta pontual: {catalog.agents.length} especialistas · {catalog.models.length} modelos instalados · {catalog.skills.length} versões de habilidades. Disponibilidade observada não concede permissões.</p>
   <div><h3>Especialistas</h3><ul>{catalog.agents.map(row=><li key={row.name}>{labels[row.name]} · {row.effective?"habilitado":"desabilitado"} · {row.implemented?"fila integrada":"fluxo separado"} {row.effective&&row.implemented&&<button type="button" onClick={()=>onAgent(row.name)}>Abrir especialista</button>}</li>)}</ul></div>
   <details><summary>Modelos compartilhados</summary><ul>{catalog.models.map(row=><li key={row.id}>{row.name} · {row.reviewed?"perfil revisado":"sem perfil revisado"} · <code>{row.digest}</code></li>)}</ul></details>
   <details><summary>Habilidades existentes</summary><ul>{catalog.skills.map(row=><li key={row.id}>{row.slug} v{row.version} · {row.ready?"ativa e dependências prontas":"não pronta"}</li>)}</ul></details>
   <h3>Salvar Dot de referência</h3>
   <label>Nome <input value={label} maxLength={80} onChange={e=>setLabel(e.target.value)}/></label>
   <label>Especialista <select value={agent} onChange={e=>setAgent(e.target.value as AgentName)}>{catalog.agents.map(row=><option key={row.name} value={row.name}>{labels[row.name]}</option>)}</select></label>
   <label>Modelo exato <select value={model} onChange={e=>setModel(e.target.value)}><option value="">Selecione</option>{catalog.models.map(row=><option key={row.id} value={row.id}>{row.name} · {row.digest.slice(0,12)}</option>)}</select></label>
   <label>Habilidade opcional <select value={skill} onChange={e=>setSkill(e.target.value)}><option value="">Nenhuma</option>{catalog.skills.map(row=><option key={row.id} value={row.id}>{row.slug} v{row.version}</option>)}</select></label>
   <button type="button" disabled={!canSave} onClick={create}>Salvar Dot</button>
  </>}
  {dots.length>0&&<><h3>Meus Dots</h3><ul>{dots.map(dot=>{
   const reasons=catalog?dotStatus(dot,catalog):null;
   return <li key={dot.id}><strong>{dot.label}</strong><p>{labels[dot.agent]} · {dot.provider} · <code>{dot.model}</code>{dot.skill?" · "+dot.skill:""}</p>
    <p>{reasons===null?"Não consultado":reasons.length?reasons.join("; "):"Referências correspondem ao catálogo consultado"}</p>
    {reasons?.length===0&&!busy&&<button type="button" onClick={()=>setHandoff(dot)}>Preparar encaminhamento</button>}
    <button type="button" onClick={()=>{if(window.confirm("Remover apenas esta referência local? Modelos, agentes e habilidades permanecem."))persist(dots.filter(row=>row.id!==dot.id));}}>Remover Dot</button></li>;
  })}</ul></>}
  {handoff&&<DotHandoffReview key={handoff.id} dot={handoff} onClose={()=>setHandoff(null)}/>}
 </section>;
}
