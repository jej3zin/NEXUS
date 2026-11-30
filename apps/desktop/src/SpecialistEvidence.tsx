import {useEffect,useRef,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
type Comparison={id:string;timestamp:string;suite:string;baseline:{name:string;digest:string};candidate:{name:string;digest:string};baseline_passed:number;candidate_passed:number;total:number;gains:number;losses:number;better_on_suite:boolean};
type Evidence={comparisons?:Comparison[];states:Record<string,number>;events:{id:number;task_id:string;state:string;timestamp:string}[];event_retention_limit:number;model_improvement_verified:boolean};
const names:Record<string,string>={queued:"Na fila",running:"Executando",completed:"Concluída",failed:"Falhou",cancelled:"Cancelada",stopping:"Interrompendo",interrupted:"Interrompida",pausing:"Pausando",paused:"Pausada"};
export function SpecialistEvidence({agent,visible=true}:{agent:string;visible?:boolean}){
 const [evidence,setEvidence]=useState<Evidence|null>(null);
 const [error,setError]=useState(false);
 const [expanded,setExpanded]=useState(false);
 const [baseline,setBaseline]=useState("");
 const [candidate,setCandidate]=useState("");
 const [models,setModels]=useState<string[]>([]);
 const [busy,setBusy]=useState(false);
 const [status,setStatus]=useState("");
 const [latest,setLatest]=useState<Comparison|null>(null);
 const execution=useRef(false);
 const evidenceRevision=useRef(0);
 useEffect(()=>{
  if(!visible||!expanded){setEvidence(null);setLatest(null);evidenceRevision.current++;return;}
  let active=true,busy=false;
  async function refresh(){
   if(!active||busy||document.hidden)return;busy=true;
   try{const result=await invoke<Evidence>("backend_agents",{action:"evidence",agent,goal:"",task:""});if(active&&!document.hidden){setEvidence(result);setError(false);if(result.comparisons?.length)setLatest(old=>old&&result.comparisons?.some(x=>x.id===old.id)?null:old);}}
   catch{if(active){evidenceRevision.current++;setEvidence(null);setLatest(null);setError(true);}}finally{busy=false;}
  }
  void refresh();const timer=window.setInterval(()=>void refresh(),5000);
  const visibility=()=>{if(document.hidden){evidenceRevision.current++;setEvidence(null);setLatest(null);}else void refresh();};
  document.addEventListener("visibilitychange",visibility);
  return()=>{active=false;evidenceRevision.current++;clearInterval(timer);document.removeEventListener("visibilitychange",visibility);};
 },[agent,visible,expanded]);
 async function evaluate(){
  if(execution.current||!visible||!expanded||!baseline.trim()||!candidate.trim()||baseline.trim()===candidate.trim()||!window.confirm("Executar seis consultas sintéticas locais? A comparação não acessa memórias, não ativa ferramentas e não altera o modelo."))return;
  execution.current=true;const revision=evidenceRevision.current;
  setBusy(true);setLatest(null);setStatus("Comparação local em execução…");
  try{const result=await invoke<Comparison>("backend_specialist_evaluation",{agent,payload:{baseline:baseline.trim(),candidate:candidate.trim(),confirmed:true}});if(revision===evidenceRevision.current&&!document.hidden)setLatest(result);setStatus("Comparação registrada. Consulte as evidências autorizadas; não implica promoção NX.");}
  catch{setStatus("Comparação não confirmada: confira disponibilidade, perfil, Guardian e recursos.");}finally{execution.current=false;setBusy(false);}
 }
 async function loadModels(){
  try{const result=await invoke<{installed:{name:string}[]}>("backend_model_router",{action:"catalog",payload:{}});setModels(result.installed.map(m=>m.name));}
  catch{setModels([]);setStatus("Catálogo indisponível. Informe os nomes exatos dos modelos instalados.");}
 }
 const comparisons=visible&&expanded&&!error&&evidence?(latest?[latest,...(evidence.comparisons??[]).filter(x=>x.id!==latest.id)]:(evidence.comparisons??[])):[];
 return <details open={expanded} onToggle={e=>setExpanded(e.currentTarget.open)}><summary>Evolução e evidências operacionais</summary>
 <p>Contagens de tarefas e transições reais, não métricas de inteligência. Nenhuma promoção NX ou melhoria do modelo é inferida.</p>
 {error?<p role="status">Evidências indisponíveis.</p>:!evidence?<p role="status">Consultando registros locais…</p>:<>
 <dl>{Object.entries(evidence.states).map(([state,count])=><div key={state}><dt>{names[state]??state}</dt><dd>{count}</dd></div>)}</dl>
 <p>Últimas {evidence.events.length} transições (retenção global: {evidence.event_retention_limit}).</p>
 {evidence.events.length===0?<p>Nenhum evento registrado desde a ativação da auditoria.</p>:<ol>{evidence.events.map(event=><li key={event.id}>{new Date(event.timestamp).toLocaleString("pt-BR")} · {names[event.state]??event.state} · tarefa {event.task_id.slice(0,8)}</li>)}</ol>}
 <p>Melhoria do modelo: não comprovada por estas evidências.</p></>}
 <h4>Comparação local de modelos</h4><p>Três questões sintéticas fixas por modelo. A pontuação exata mede somente este conjunto; não é uma avaliação geral de inteligência. Perfil com modelo fixo bloqueia a comparação.</p><button disabled={busy} onClick={()=>void loadModels()}>Consultar modelos instalados</button><datalist id={"evaluation-models-"+agent}>{models.map(m=><option key={m} value={m}/>)}</datalist><label>Modelo de referência<input maxLength={200} list={"evaluation-models-"+agent} disabled={busy} value={baseline} onChange={e=>setBaseline(e.target.value)}/></label><label>Modelo candidato<input maxLength={200} list={"evaluation-models-"+agent} disabled={busy} value={candidate} onChange={e=>setCandidate(e.target.value)}/></label><button disabled={busy||!visible||!expanded||!baseline.trim()||!candidate.trim()||baseline.trim()===candidate.trim()} onClick={()=>void evaluate()}>Comparar modelos locais</button><p role="status">{status}</p>{comparisons.map(x=><article key={x.id}><p>{new Date(x.timestamp).toLocaleString("pt-BR")} · {x.suite}</p><p>Referência: {x.baseline.name} ({x.baseline.digest.slice(0,12)}) — {x.baseline_passed}/{x.total}</p><p>Candidato: {x.candidate.name} ({x.candidate.digest.slice(0,12)}) — {x.candidate_passed}/{x.total}</p><p>Ganhos: {x.gains} · regressões: {x.losses} · {x.better_on_suite?"Melhor neste conjunto, sem regressões":"Sem melhoria estrita neste conjunto"}</p></article>)}
 </details>;
}
