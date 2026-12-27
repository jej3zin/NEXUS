import {useEffect,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {PAGE_SIZE,parseTaskHistory,type TaskHistory} from "./developerMetadata";

const labels={draft:"Rascunho",open:"Aberto",changes_requested:"Alterações solicitadas",approved:"Aprovado (histórico)",closed:"Fechado"};
export function DeveloperTaskTracker({ids}:{ids:string[]}){
 const [selected,setSelected]=useState("");
 const [snapshot,setSnapshot]=useState<TaskHistory|null>(null);
 const [error,setError]=useState(false);
 const id=ids.includes(selected)?selected:"";
 useEffect(()=>{
  if(!id)return;
  let alive=true,pending=false,epoch=0;
  function clear(){epoch++;setSnapshot(null);setError(false);}
  async function read(){
   if(!alive||document.hidden||pending)return;
   pending=true;const revision=++epoch;
   const valid=()=>alive&&!document.hidden&&revision===epoch;
   try{
    const result=parseTaskHistory(await invoke<unknown>("backend_developer",{action:"history",id,limit:PAGE_SIZE,offset:0,payload:null}),id);
    if(valid()){setSnapshot(result);setError(false);}
   }catch{if(valid()){setSnapshot(null);setError(true);}}
   finally{pending=false;}
  }
  function visibility(){if(document.hidden)clear();else void read();}
  void read();const timer=window.setInterval(()=>void read(),5000);
  document.addEventListener("visibilitychange",visibility);
  return()=>{alive=false;epoch++;clearInterval(timer);document.removeEventListener("visibilitychange",visibility);};
 },[id]);
 if(!ids.length)return null;
 const current=snapshot?.record.id===id?snapshot:null;
 return <section className="chat-settings-fields" aria-label="Tarefas Developer desta conversa">
  <h3>Tarefas Developer</h3>
  <p>Últimos 10 IDs vinculados. Consultas locais; nenhuma execução autorizada.</p>
  {ids.map(key=><button key={key} type="button" aria-pressed={key===id} onClick={()=>{setSnapshot(null);setError(false);setSelected(key===id?"":key);}}>{key===id?"Fechar acompanhamento":"Acompanhar tarefa"} · {key}</button>)}
  {id&&(error?<p role="alert">Developer indisponível, acesso revogado ou registro inválido.</p>:current?<div role="status">
   <strong>{current.record.title}</strong><p>Estado do registro: {labels[current.record.state]}. Não representa execução ou conclusão funcional.</p>
   {current.page.items.length>0&&<details><summary>Evento mais recente</summary><time>{current.page.items[0].created_at}</time><pre>{current.page.items[0].event.slice(0,2000)}{current.page.items[0].event.length>2000?"… (trecho)":""}</pre></details>}
  </div>:<p role="status">Consultando registro local…</p>)}
 </section>;
}
