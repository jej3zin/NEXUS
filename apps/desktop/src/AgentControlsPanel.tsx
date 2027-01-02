import {DelegationHistory} from "./DelegationHistory";
import {useEffect,useRef,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import "./agentConstellation.css";
import {SpecialistProfile} from "./SpecialistProfile";
import {SpecialistConversation} from "./SpecialistConversation";
import {SpecialistEvidence} from "./SpecialistEvidence";
import {parsePreferences} from "./spectralState";
type Agent={name:string;description:string;enabled:boolean;effective:boolean;implemented:boolean};
type Area={area:string;enabled:boolean;agents:Agent[]};
type Activity={id:string;agent:string;state:string;created_at?:string};
type Snapshot={areas:Area[];running:Activity[];activity?:Activity[]};
type LiveHandoff={project_id:string;objective:string;task_key:string;target:string;sources:{agent:string;task_key:string}[];state:"running";completed:number;total:number};
type Handoff={project_id:string;objective:string;project_state:string;target:string;task_key:string;title:string;state:string;sources:{task_key:string;agent:string;title:string}[];completed:number;total:number};
const labels:Record<string,string>={planning:"Planejamento",memory:"Memória",review:"Revisão",coding:"Programação"};
const names:Record<string,string>={planner:"Planejador",archivist:"Arquivista",reviewer:"Revisor",developer:"Programador"};
function nameOf(agent:Agent){return names[agent.name]??agent.name;}
function readMotion(){try{return parsePreferences(localStorage.getItem("nexus.spectral.preferences.v1")).motion;}catch{return false;}}
export function AgentControlsPanel({visible=true,model="",onSelect,onGuardian,onKnowledge,onResources}:{visible?:boolean;model?:string;onSelect?:(agent:string)=>void;onGuardian?:()=>void;onKnowledge?:()=>void;onResources?:()=>void}={}){
 const [motion,setMotion]=useState(readMotion);
 const [data,setData]=useState<Snapshot|null>(null);
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState("");
 const [query,setQuery]=useState("");
 const [selected,setSelected]=useState<string|null>(null);
 const [handoffs,setHandoffs]=useState<Handoff[]>([]);
 const [synergyError,setSynergyError]=useState(false);
 const [live,setLive]=useState<LiveHandoff[]>([]);
 const [liveError,setLiveError]=useState(false);
 const [selectedHandoff,setSelectedHandoff]=useState<string|null>(null);
 function chooseSpecialist(name:string|null){
  setSelectedHandoff(null);
  setSelected(name);
 }
 const lock=useRef(false);
 const active=useRef(true);
 const read=()=>invoke<Snapshot>("backend_agent_controls",{kind:"",name:"",enabled:null});
 async function refresh(){
  if(lock.current)return;
  lock.current=true;setBusy(true);setError("");
  try{
   const result=await read();
   if(!active.current)return;
   setData(result);
   try{
    const entries=await invoke<Handoff[]>("backend_agents",{action:"collaborations",agent:"",goal:"",task:""});
    if(!active.current)return;
    setHandoffs(entries);
    setSelectedHandoff(id=>entries.some(h=>h.project_id+":"+h.task_key===id)?id:null);
    setSynergyError(false);
   }catch{
    if(active.current){setHandoffs([]);setSelectedHandoff(null);setSynergyError(true);}
   }
  }catch{
   if(active.current){setData(null);setHandoffs([]);setSelectedHandoff(null);setError("Configurações indisponíveis.");}
  }finally{lock.current=false;if(active.current)setBusy(false);}
 }
 useEffect(()=>{active.current=true;return()=>{active.current=false;};},[]);
 useEffect(()=>{const update=()=>setMotion(readMotion());update();window.addEventListener("nexus:spectral-preferences",update);window.addEventListener("storage",update);return()=>{window.removeEventListener("nexus:spectral-preferences",update);window.removeEventListener("storage",update);};},[visible]);
 useEffect(()=>{if(!visible)return;void refresh();const timer=window.setInterval(()=>{if(!document.hidden)void refresh();},15000);return()=>clearInterval(timer);},[visible]);
 useEffect(()=>{
  if(!visible){setLive([]);setSelectedHandoff(null);return;}
  let valid=true,pending=false;
  async function readLive(){
   if(!valid||pending||document.hidden){if(document.hidden)setLive([]);return;}
   pending=true;
   try{const result=await invoke<LiveHandoff[]>("backend_agents",{action:"collaboration-activity",agent:"",goal:"",task:""});if(valid&&!document.hidden){setLive(result);setLiveError(false);}}
   catch{if(valid){setLive([]);setLiveError(true);}}finally{pending=false;}
  }
  void readLive();const timer=window.setInterval(()=>void readLive(),2000);
  const visibility=()=>{if(document.hidden)setLive([]);else void readLive();};
  document.addEventListener("visibilitychange",visibility);
  return()=>{valid=false;clearInterval(timer);document.removeEventListener("visibilitychange",visibility);};
 },[visible]);
 async function change(kind:string,name:string,enabled:boolean){
  if(lock.current)return;lock.current=true;setBusy(true);setError("");
  try{
   const current=await read();if(!active.current)return;setData(current);
   const targets=kind==="all_optional"?current.areas.flatMap(a=>a.agents.map(g=>g.name)):kind==="area"?current.areas.find(a=>a.area===name)?.agents.map(a=>a.name)??[]:[name];
   const count=current.running.filter(t=>targets.includes(t.agent)).length;
   if(!window.confirm((enabled?"Ativar":"Desativar")+" "+(kind==="all_optional"?"todos os agentes opcionais":name)+"? "+(!enabled?"Tarefas em andamento identificadas: "+count+". A interrupção pode não ser imediata.":"A mudança não concede permissões nem inicia tarefas.")))return;
   const next=await invoke<Snapshot>("backend_agent_controls",{kind,name,enabled});
   if(active.current)setData(next);
  }catch{if(active.current){setError("Não foi possível confirmar a alteração. Atualize os estados.");setData(null);}}
  finally{lock.current=false;if(active.current)setBusy(false);}
 }
 const all=data?.areas.flatMap(a=>a.agents.map(g=>({...g,area:a.area,areaEnabled:a.enabled})))??[];
 const filtered=all.filter(g=>(nameOf(g)+" "+g.description+" "+g.area).toLocaleLowerCase().includes(query.toLocaleLowerCase()));
 const current=all.find(g=>g.name===selected);
 const chosen=handoffs.find(h=>h.project_id+":"+h.task_key===selectedHandoff);
 const liveParticipants=new Set(live.flatMap(h=>[h.target,...h.sources.map(x=>x.agent)]));
 const participants=new Set(chosen?[chosen.target,...chosen.sources.map(x=>x.agent)]:liveParticipants);
 const highlight=!!chosen||liveParticipants.size>0;
 function state(g:Agent){const tasks=data?.running.filter(t=>t.agent===g.name)??[];if(g.name==="developer"&&!g.implemented)return g.effective?"Painel local · fila cognitiva pendente":"Desabilitado · fila cognitiva pendente";return !g.implemented?"Integração futura":tasks.some(t=>t.state==="stopping")?"Interrompendo":tasks.some(t=>t.state==="pausing")?"Pausando":tasks.some(t=>t.state==="running")?"Executando":!g.effective?"Desabilitado":data?.activity?.some(t=>t.agent===g.name&&t.state==="paused")?"Tarefa pausada":"Disponível";}
 return <section className="agent-constellation" data-motion={motion&&visible}><header><h2>Constelação de Inteligências</h2><p>Uma identidade, múltiplas especializações. Guardian e núcleo operacional permanecem protegidos.</p></header>
 <button disabled={busy} onClick={()=>void refresh()}>Atualizar estados</button><p role="status">{error||(!data?"Consultando catálogo local…":"")}</p>
 {data&&<><p>{all.filter(g=>g.effective).length} habilitados · {all.filter(g=>!g.effective).length} desabilitados · {all.filter(g=>!g.implemented).length} integração futura</p>
 <button disabled={busy||!all.length||all.every(g=>g.effective)} onClick={()=>void change("all_optional","optional",true)}>Ativar opcionais</button>
 <button disabled={busy||!all.length||all.every(g=>!g.effective)} onClick={()=>void change("all_optional","optional",false)}>Desativar opcionais</button>
 <label>Pesquisar especialização <input value={query} onChange={e=>setQuery(e.target.value)} maxLength={100}/></label>
 <div className="agent-orbit" aria-label="Constelação de agentes">
 <svg viewBox="0 0 400 300" aria-hidden="true"><circle cx="200" cy="150" r="100" fill="none" stroke="#7540bc55"/><circle cx="200" cy="150" r="4" fill="#fff"/>{filtered.map((g,i)=>{const angle=i/Math.max(1,filtered.length)*Math.PI*2-Math.PI/2;return <line key={g.name} x1="200" y1="150" x2={200+100*Math.cos(angle)} y2={150+100*Math.sin(angle)} stroke="#ad79ec" strokeWidth={participants.has(g.name)?2.5:1} className={!chosen&&liveParticipants.has(g.name)?"synergy-live-edge":undefined} opacity={highlight?(participants.has(g.name)?1:.12):g.effective?.6:.18}/>;})}</svg>
 {filtered.map((g,i)=>{const angle=i/Math.max(1,filtered.length)*Math.PI*2-Math.PI/2;return <button key={g.name} className="agent-point" style={{left:(200+100*Math.cos(angle))/4+"%",top:(150+100*Math.sin(angle))/3+"%"}} data-state={state(g)} data-participant={participants.has(g.name)} data-live={!chosen&&liveParticipants.has(g.name)} aria-pressed={selected===g.name} title={nameOf(g)+" · "+state(g)} aria-label={nameOf(g)+" · "+state(g)} onClick={()=>chooseSpecialist(g.name)}>{nameOf(g).slice(0,1)}</button>;})}</div>
 {filtered.length===0&&<p>Nenhuma especialização encontrada.</p>}
 {data.areas.map(a=><article key={a.area}><h3>{labels[a.area]??a.area}</h3><label><input type="checkbox" checked={a.enabled} disabled={busy} onChange={e=>void change("area",a.area,e.target.checked)}/>Área habilitada</label>{filtered.filter(g=>g.area===a.area).map(g=><div className="agent-list-row" key={g.name}><button aria-pressed={selected===g.name} onClick={()=>chooseSpecialist(g.name)}>{nameOf(g)}</button><span>{state(g)}</span><label><input type="checkbox" checked={g.enabled} disabled={busy} onChange={e=>void change("agent",g.name,e.target.checked)}/>Habilitar</label></div>)}</article>)}
 {current&&<article className="agent-individual" key={current.name}><button onClick={()=>chooseSpecialist(null)}>Voltar à central</button><h3>{nameOf(current)}</h3><p>{current.name==="developer"?"Programação local: registros e evidências na Órbita Operacional. Operações Git e revisão humana usam controladores de terminal; a fila cognitiva autônoma ainda não está implementada.":current.description}</p><p>Estado: {state(current)} · área {current.areaEnabled?"habilitada":"desabilitada"}</p><p>Tarefas em execução ou interrupção: {data.running.filter(t=>t.agent===current.name).length}</p>
 <button disabled={!current.implemented||!current.effective||!onSelect} onClick={()=>onSelect?.(current.name)}>Abrir tarefas do especialista</button><button onClick={()=>void refresh()} disabled={busy}>Diagnosticar disponibilidade</button><button onClick={onGuardian} disabled={!onGuardian}>Guardian</button><button onClick={onResources} disabled={!onResources}>Recursos globais</button><button onClick={onKnowledge} disabled={!onKnowledge}>Conhecimento local</button>
 {current.implemented&&<><SpecialistConversation key={current.name} agent={current.name} label={nameOf(current)} model={model} enabled={current.effective}/><SpecialistProfile key={"profile:"+current.name} agent={current.name}/><SpecialistEvidence key={"evidence:"+current.name} agent={current.name} visible={visible}/></>}<p>Evolução do modelo: ainda não verificada. Pausa e retomada explícitas estão no controlador de tarefas; não equivalem a desabilitar.</p></article>}
 <section className="agent-synergy"><h3>Sinergia — atividade e transferências confirmadas</h3>{liveError?<p role="status">Atividade em andamento indisponível.</p>:live.length===0?<p>Nenhuma tarefa colaborativa em execução na última consulta.</p>:<><p>Execução sequencial em andamento (consulta a cada 2 segundos). Não representa modelos simultâneos.</p>{live.map(h=><article key={h.project_id+":"+h.task_key}><p>{h.objective} · {h.task_key}</p><p>{h.sources.map(x=>names[x.agent]??x.agent).join(", ")} → {names[h.target]??h.target}</p><progress value={h.completed} max={h.total}/><small>{h.completed}/{h.total} tarefas aceitas</small></article>)}</>}{synergyError?<p role="status">Histórico de colaboração indisponível.</p>:handoffs.length===0?<p>Nenhuma transferência confirmada entre especialistas.</p>:<><p>Registros de execução sequencial com resultados aceitos; não indicam processamento simultâneo.</p>{handoffs.map(h=><article key={h.project_id+":"+h.task_key}><button aria-pressed={chosen===h} onClick={()=>{setSelectedHandoff(chosen===h?null:h.project_id+":"+h.task_key);setQuery("");}}>{h.objective} · {h.title}</button><p>{h.sources.map(x=>names[x.agent]??x.agent).join(", ")} → {names[h.target]??h.target} · {h.state==="completed"?"Resultado aceito":"Aguardando revisão"}</p>{chosen===h&&<><p>Projeto: {h.completed}/{h.total} tarefas aceitas · {h.project_state}</p><progress value={h.completed} max={h.total}/><p>Dependências aceitas:</p>{h.sources.map(x=><button key={x.task_key} onClick={()=>chooseSpecialist(x.agent)}>{x.title} · {names[x.agent]??x.agent}</button>)}<button onClick={()=>chooseSpecialist(h.target)}>Abrir especialista destinatário</button>
 {visible&&<DelegationHistory scope={{kind:"formal",project:h.project_id,task:h.task_key,agent:h.target,state:h.state}}/>}</>}</article>)}</>}</section>
 </>}
 </section>;
}
