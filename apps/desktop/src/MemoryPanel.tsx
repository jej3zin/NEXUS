import {memoryChanged,memoryChangedEvent} from "./memoryChanged";
import React, {useEffect,useState,useRef} from "react";
import {AdvancedMemoryPanel} from "./AdvancedMemoryPanel";
import {MemoryGraph} from "./MemoryGraph";
import {invoke} from "@tauri-apps/api/core";
import {notify} from "./notifications";
type Memory = {id:string;content:string;source:string};
export function MemoryPanel({visible=true,context}:{visible?:boolean;context?:{id:string}}){
 const [revision,setRevision]=useState(0);
 const [selection,setSelection]=useState<{id:string;seq:number}|undefined>();
 const editor=useRef<HTMLDivElement>(null);
 const sequence=useRef(0);
 useEffect(()=>{const changed=()=>{setRevision(v=>v+1);setItems([]);};window.addEventListener(memoryChangedEvent,changed);return()=>window.removeEventListener(memoryChangedEvent,changed);},[]);
 function manage(id:string){setSelection({id,seq:++sequence.current});requestAnimationFrame(()=>editor.current?.scrollIntoView({block:"nearest"}));}
 useEffect(()=>{if(context)manage(context.id);},[context]);
 const [items,setItems]=useState<Memory[]>([]);
 const [query,setQuery]=useState("");
 const [model,setModel]=useState("");
 const [status,setStatus]=useState("");
 const [busy,setBusy]=useState(false);
 async function run(action:string,value=query){
  setBusy(true);setStatus("");
  try {
   const result=await invoke<unknown>("backend_memory",{action,query:value,model});
   if(action==="add"||action==="delete"){memoryChanged();notify("success",action==="add"?"Memória registrada":"Memória excluída","Operação local confirmada.",{source:"memory"});}
   if(Array.isArray(result))setItems(result);
   else if(action==="vault")setStatus("Exportação concluída.");
   else {setItems(await invoke<Memory[]>("backend_memory",{action:"list",query:"",model:""}));if(action==="add")setQuery("");}
  } catch {setStatus("Operação de memória indisponível.");}
  finally {setBusy(false);}
 }
 return <section><h2>Memória local</h2><MemoryGraph revision={revision} visible={visible} onManage={manage}/><label>Conteúdo ou busca <textarea value={query} maxLength={16000} onChange={e=>setQuery(e.target.value)}/></label><button disabled={busy||!query.trim()} onClick={()=>run("add")}>Salvar</button><button disabled={busy} onClick={()=>run("list")}>Listar</button><button disabled={busy||!query.trim()||query.length>500} onClick={()=>run("search")}>Buscar texto</button><label>Modelo de embeddings local <input value={model} onChange={e=>setModel(e.target.value)}/></label><button disabled={busy||!model.trim()||!query.trim()||query.length>500} onClick={()=>run("semantic")}>Buscar significado</button><button disabled={busy} onClick={()=>run("vault")}>Exportar para Vault</button><p role="status">{status}</p>{items.map(item=><article key={item.id}><p>{item.content}</p><small>{item.source}</small><button disabled={busy} onClick={()=>{if(window.confirm("Excluir memória do banco? Cópias exportadas permanecem."))run("delete",item.id);}}>Excluir</button></article>)}<div ref={editor}><AdvancedMemoryPanel selection={selection} visible={visible}/></div></section>;
}
