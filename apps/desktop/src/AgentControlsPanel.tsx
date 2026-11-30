import {useEffect,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
type Agent={name:string;description:string;enabled:boolean;effective:boolean;implemented:boolean};
type Area={area:string;enabled:boolean;agents:Agent[]};
type Snapshot={areas:Area[];running:{id:string;agent:string;state:string}[]};
const labels:Record<string,string>={planning:"Planejamento",memory:"Memória",review:"Revisão",coding:"Programação"};
export function AgentControlsPanel(){
 const [data,setData]=useState<Snapshot|null>(null);
 const [busy,setBusy]=useState(false);
 const [error,setError]=useState("");
 async function refresh(){
  setBusy(true);setError("");
  try{setData(await invoke<Snapshot>("backend_agent_controls",{kind:"",name:"",enabled:null}));}
  catch{setError("Configurações indisponíveis.");}finally{setBusy(false);}
 }
 useEffect(()=>{void refresh();},[]);
 async function change(kind:string,name:string,enabled:boolean){
  setBusy(true);setError("");
  try{
   const current=await invoke<Snapshot>("backend_agent_controls",{kind:"",name:"",enabled:null});
   setData(current);
   const names=kind==="area"?current.areas.find(a=>a.area===name)?.agents.map(a=>a.name)??[]:[name];
   const count=current.running.filter(t=>names.includes(t.agent)).length;
   if(!enabled&&!window.confirm("Desativar? Tarefas em andamento identificadas: "+count+". A interrupção pode não ser imediata."))return;
   setData(await invoke<Snapshot>("backend_agent_controls",{kind,name,enabled}));
  }catch{setError("Não foi possível confirmar a alteração.");}finally{setBusy(false);}
 }
 return <section><h2>Configurações — Agentes e áreas</h2><p>Disponibilidade não concede permissões do Guardian.</p><button disabled={busy} onClick={refresh}>Atualizar estados</button><p role="alert">{error}</p>{data?.areas.map(a=><article key={a.area}><h3>{labels[a.area]??a.area}</h3><label><input type="checkbox" checked={a.enabled} disabled={busy} onChange={e=>void change("area",a.area,e.target.checked)}/> Área ativada</label>{a.agents.map(g=><div key={g.name}><label><input type="checkbox" checked={g.enabled} disabled={busy} onChange={e=>void change("agent",g.name,e.target.checked)}/> {g.name}</label><p>{g.description} — {!g.implemented?"Integração futura":g.effective?"Disponível":a.enabled?"Agente desativado":"Área desativada"}</p><small>{g.name==="developer"?"Execuções locais não aparecem nesta fila; desativar solicita interrupção.":<>Tarefas em andamento: {data.running.filter(t=>t.agent===g.name).length}</>}</small></div>)}</article>)}</section>;
}
