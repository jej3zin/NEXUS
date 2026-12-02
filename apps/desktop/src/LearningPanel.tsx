import {memoryChanged} from "./memoryChanged";
import React, {useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {notify} from "./notifications";
type Memory = {id:string;content:string;source:string};
type Proposal = {id:string;kind:string;content:string;source:string;confidence:number;state:string;review_note:string|null;related?:Memory[]};
export function LearningPanel(){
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
   if(action==="propose"){setContent("");notify("info","Proposta registrada","Uma proposta de aprendizado foi criada.",{source:"learning"});}
   if(action==="review"){if(decision==="approved")memoryChanged();setNote("");notify("success","Revisão registrada","A decisão de aprendizado foi registrada pelo backend.",{source:"learning:"+item});}
  }catch{setError("Operação de aprendizado indisponível.");}
  finally{setBusy(false);}
 }
 return <section><h2>Aprendizado supervisionado</h2><label>Tipo <select value={kind} onChange={e=>setKind(e.target.value)}>{["feedback","correction","experience","knowledge"].map(k=><option key={k}>{k}</option>)}</select></label><label>Conteúdo <textarea maxLength={16000} value={content} onChange={e=>setContent(e.target.value)}/></label><label>Fonte <input maxLength={500} value={source} onChange={e=>setSource(e.target.value)}/></label><label>Confiança declarada (0–1) <input type="number" min="0" max="1" step="0.1" value={confidence} onChange={e=>setConfidence(e.target.value)}/></label><button disabled={busy||!content.trim()||!source.trim()||!confidence.trim()||Number(confidence)<0||Number(confidence)>1} onClick={()=>run("propose")}>Propor aprendizado</button><button disabled={busy} onClick={()=>run("list")}>Atualizar</button><label>Justificativa da revisão <textarea maxLength={2000} value={note} onChange={e=>setNote(e.target.value)}/></label><p role="alert">{error}</p>{items.map(p=><article key={p.id}><p>{p.kind} — {p.state} — {p.confidence}</p><p>{p.content}</p><small>{p.source}</small>{p.related?.map(m=><p key={m.id}>Memória relacionada (revisar): {m.content}</p>)}<p>{p.review_note}</p><button disabled={busy||p.state!=="pending"||!note.trim()} onClick={()=>{if(window.confirm("Aprovar e adicionar à memória sem substituir registros existentes?"))run("review",p.id,"approved");}}>Aprovar</button><button disabled={busy||p.state!=="pending"||!note.trim()} onClick={()=>run("review",p.id,"rejected")}>Rejeitar</button></article>)}</section>;
}
