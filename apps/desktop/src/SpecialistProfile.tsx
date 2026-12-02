import {useEffect,useRef,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
type Profile={tools:string[];timeout_seconds:number;max_tool_calls:number;context_tokens:number;output_tokens:number;cpu_threads:number;minimum_available_ram_mib:number;model:string|null};
type Snapshot={profile:Profile;revision:number;guardian_allowed:string[];history:{timestamp:string;revision:number}[]};
const tools:Record<string,string>={memory_search:"Consultar memória",research_plan:"Propor pesquisa offline",skill_list:"Listar habilidades",skill_run:"Executar habilidade ativa aprovada"};
const limits=[["timeout_seconds","Tempo máximo (segundos)",5,120],["max_tool_calls","Chamadas de ferramentas",0,3],["context_tokens","Contexto (tokens)",512,4096],["output_tokens","Saída por resposta (tokens)",32,512],["cpu_threads","Threads solicitadas ao Ollama",1,2],["minimum_available_ram_mib","RAM disponível mínima (MiB)",512,32768]] as const;
export function SpecialistProfile({agent}:{agent:string}){
 const [snapshot,setSnapshot]=useState<Snapshot|null>(null);
 const [draft,setDraft]=useState<Profile|null>(null);
 const [busy,setBusy]=useState(false);
 const [status,setStatus]=useState("");
 const seq=useRef(0),lock=useRef(false);
 async function read(){
  if(lock.current)return;lock.current=true;
  const id=++seq.current;setBusy(true);setStatus("");
  try{const result=await invoke<Snapshot>("backend_agent_profile",{agent,payload:null});if(id===seq.current){setSnapshot(result);setDraft(result.profile);}}
  catch{if(id===seq.current){setSnapshot(null);setDraft(null);setStatus("Perfil indisponível. Confira o Guardian.");}}
  finally{lock.current=false;if(id===seq.current)setBusy(false);}
 }
 useEffect(()=>{void read();return()=>{seq.current++;};},[agent]);
 async function save(){
  if(!draft||!snapshot||lock.current||!window.confirm("Salvar limites e permissões locais? Operações em andamento deste especialista serão interrompidas. O Guardian continua sendo a autoridade superior."))return;
  lock.current=true;setBusy(true);setStatus("");const id=++seq.current;
  try{const result=await invoke<Snapshot>("backend_agent_profile",{agent,payload:{confirmed:true,expected_revision:snapshot.revision,profile:draft}});if(id===seq.current){setSnapshot(result);setDraft(result.profile);setStatus("Perfil confirmado pelo backend.");}}
  catch{if(id===seq.current){setSnapshot(null);setDraft(null);setStatus("Alteração não confirmada. Recarregue o perfil antes de tentar novamente.");}}
  finally{lock.current=false;if(id===seq.current)setBusy(false);}
 }
 return <section><h4>Permissões e recursos individuais</h4><button disabled={busy} onClick={()=>void read()}>Recarregar perfil</button><p role="status">{status}</p>{snapshot&&draft&&<>
 <p>Revisão {snapshot.revision}. Permissões individuais apenas restringem o conjunto permitido; nunca liberam internet, arquivos ou ações bloqueadas pelo Guardian.</p>
 {Object.entries(tools).map(([key,label])=><label key={key}><input type="checkbox" disabled={busy} checked={draft.tools.includes(key)} onChange={e=>setDraft(old=>old?{...old,tools:e.target.checked?[...old.tools,key]:old.tools.filter(x=>x!==key)}:old)}/>{label} · {snapshot.guardian_allowed.includes(key)?"Guardian permite":"Guardian não permite diretamente"}</label>)}
 {limits.map(([key,label,min,max])=><label key={key}>{label}<input type="number" min={min} max={max} step={1} disabled={busy} value={draft[key]} onChange={e=>setDraft(old=>old?{...old,[key]:Number(e.target.value)}:old)}/></label>)}
 <label>Modelo local fixo (opcional)<input disabled={busy} maxLength={200} value={draft.model??""} onChange={e=>setDraft(old=>old?{...old,model:e.target.value||null}:old)}/></label>
 <p>Tempo e ferramentas são limitados pelo executor. Threads e tokens são parâmetros solicitados ao Ollama; RAM é requisito de admissão, não teto isolado por agente.</p>
 <button disabled={busy||JSON.stringify(draft)===JSON.stringify(snapshot.profile)||limits.some(([key,,min,max])=>!Number.isInteger(draft[key])||draft[key]<min||draft[key]>max)} onClick={()=>void save()}>Salvar perfil</button>
 <details><summary>Histórico de revisões do perfil</summary>{snapshot.history.length?snapshot.history.map(x=><p key={x.revision}>{new Date(x.timestamp).toLocaleString("pt-BR")} · revisão {x.revision}</p>):<p>Nenhuma alteração registrada.</p>}</details></>}</section>;
}
