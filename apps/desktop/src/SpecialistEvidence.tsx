import {useEffect,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
type Evidence={states:Record<string,number>;events:{id:number;task_id:string;state:string;timestamp:string}[];event_retention_limit:number;model_improvement_verified:boolean};
const names:Record<string,string>={queued:"Na fila",running:"Executando",completed:"Concluída",failed:"Falhou",cancelled:"Cancelada",stopping:"Interrompendo",interrupted:"Interrompida",pausing:"Pausando",paused:"Pausada"};
export function SpecialistEvidence({agent,visible=true}:{agent:string;visible?:boolean}){
 const [evidence,setEvidence]=useState<Evidence|null>(null);
 const [error,setError]=useState(false);
 const [expanded,setExpanded]=useState(false);
 useEffect(()=>{
  if(!visible||!expanded){setEvidence(null);return;}
  let active=true,busy=false;
  async function refresh(){
   if(!active||busy||document.hidden)return;busy=true;
   try{const result=await invoke<Evidence>("backend_agents",{action:"evidence",agent,goal:"",task:""});if(active){setEvidence(result);setError(false);}}
   catch{if(active){setEvidence(null);setError(true);}}finally{busy=false;}
  }
  void refresh();const timer=window.setInterval(()=>void refresh(),5000);
  return()=>{active=false;clearInterval(timer);};
 },[agent,visible,expanded]);
 return <details open={expanded} onToggle={e=>setExpanded(e.currentTarget.open)}><summary>Evolução e evidências operacionais</summary>
 <p>Contagens de tarefas e transições reais, não métricas de inteligência. Nenhuma promoção NX ou melhoria do modelo é inferida.</p>
 {error?<p role="status">Evidências indisponíveis.</p>:!evidence?<p role="status">Consultando registros locais…</p>:<>
 <dl>{Object.entries(evidence.states).map(([state,count])=><div key={state}><dt>{names[state]??state}</dt><dd>{count}</dd></div>)}</dl>
 <p>Últimas {evidence.events.length} transições (retenção global: {evidence.event_retention_limit}).</p>
 {evidence.events.length===0?<p>Nenhum evento registrado desde a ativação da auditoria.</p>:<ol>{evidence.events.map(event=><li key={event.id}>{new Date(event.timestamp).toLocaleString("pt-BR")} · {names[event.state]??event.state} · tarefa {event.task_id.slice(0,8)}</li>)}</ol>}
 <p>Melhoria do modelo: não comprovada por estas evidências.</p></>}
 </details>;
}
