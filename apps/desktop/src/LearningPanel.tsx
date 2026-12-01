import {memoryChanged} from "./memoryChanged";
import React, {useRef,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {notify} from "./notifications";
import {MAX_RECOVERY_BYTES,previewRecoveryImport,recoveryImportPayload} from "./recoveryImport";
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
 const [archive,setArchive]=useState("");
 const [digest,setDigest]=useState("");
 const [preview,setPreview]=useState<ReturnType<typeof previewRecoveryImport>|null>(null);
 const active=useRef(false);
 async function refresh(){setItems(await invoke<Proposal[]>("backend_learning",{action:"list",item:"",payload:{}}));}
 async function run(action:string,item="",decision=""){
  if(active.current)return;
  active.current=true;setBusy(true);setError("");
  try{
   if(action!=="list")await invoke("backend_learning",{action,item,payload:action==="propose"?{kind,content,source,confidence:Number(confidence)}:{decision,note}});
   await refresh();
   if(action==="propose"){setContent("");notify("info","Proposta registrada","Uma proposta de aprendizado foi criada.",{source:"learning"});}
   if(action==="review"){if(decision==="approved")memoryChanged();setNote("");notify("success","Revisão registrada","A decisão de aprendizado foi registrada pelo backend.",{source:"learning:"+item});}
  }catch{setError("Operação de aprendizado indisponível.");}
  finally{active.current=false;setBusy(false);}
 }
 function inspectArchive(){
  setError("");setPreview(null);
  try{setPreview(previewRecoveryImport(archive,digest));}
  catch{setError("Arquivo ou digest declarado inválido. Nenhuma importação realizada.");}
 }
 async function importArchive(){
  if(active.current||!preview||preview.record!==archive||preview.expected_record_sha256!==digest)return;
  if(!window.confirm("Você conferiu o digest com o mantenedor e revisou as evidências? Importar apenas para a fila de aprendizado, sem aprovar a memória?"))return;
  active.current=true;setBusy(true);setError("");
  try{
   const result=await invoke<{created:boolean}>("backend_learning",{action:"import-recovery",item:"",payload:recoveryImportPayload(preview,true)});
   setArchive("");setDigest("");setPreview(null);
   notify("info",result.created?"Experiência importada":"Experiência já registrada",result.created?"A experiência aguarda revisão.":"A decisão anterior foi preservada.",{source:"learning"});
   try{await refresh();}catch{setError("Importação registrada. Não foi possível atualizar a lista; use Atualizar.");}
  }catch{setError("Importação negada ou indisponível. Confira o arquivo, o digest e as permissões.");}
  finally{active.current=false;setBusy(false);}
 }
 return <section><h2>Aprendizado supervisionado</h2><label>Tipo <select value={kind} onChange={e=>setKind(e.target.value)}>{["feedback","correction","experience","knowledge"].map(k=><option key={k}>{k}</option>)}</select></label><label>Conteúdo <textarea maxLength={16000} value={content} onChange={e=>setContent(e.target.value)}/></label><label>Fonte <input maxLength={500} value={source} onChange={e=>setSource(e.target.value)}/></label><label>Confiança declarada (0–1) <input type="number" min="0" max="1" step="0.1" value={confidence} onChange={e=>setConfidence(e.target.value)}/></label><button disabled={busy||!content.trim()||!source.trim()||!confidence.trim()||Number(confidence)<0||Number(confidence)>1} onClick={()=>run("propose")}>Propor aprendizado</button><button disabled={busy} onClick={()=>run("list")}>Atualizar</button>
 <details><summary>Importar experiência de recuperação</summary>
 <p>Cole o JSON arquivado pela manutenção e o digest obtido separadamente. A visualização confere o formato e o digest declarado; o backend verifica a integridade. A origem e a melhoria operacional não são atestadas.</p>
 <label>Registro JSON <textarea disabled={busy} maxLength={MAX_RECOVERY_BYTES} value={archive} onChange={e=>{setArchive(e.target.value);setPreview(null);setError("");}}/></label>
 <label>SHA-256 do registro conferido com o mantenedor <input disabled={busy} autoComplete="off" spellCheck={false} maxLength={64} value={digest} onChange={e=>{setDigest(e.target.value);setPreview(null);setError("");}}/></label>
 <button disabled={busy||!archive.trim()||!/^[0-9a-f]{64}$/.test(digest)} onClick={inspectArchive}>Visualizar experiência</button>
 {preview&&<article><h3>Experiência declarada — revisão necessária</h3><p style={{overflowWrap:"anywhere",whiteSpace:"pre-wrap"}}>{preview.content}</p><small style={{overflowWrap:"anywhere"}}>{preview.source}</small><p>Importar não aprova a experiência nem altera a memória.</p><button disabled={busy} onClick={importArchive}>Confirmar importação pendente</button></article>}
 </details>
 <label>Justificativa da revisão <textarea maxLength={2000} value={note} onChange={e=>setNote(e.target.value)}/></label><p role="alert">{error}</p>{items.map(p=><article key={p.id}><p>{p.kind} — {p.state} — {p.confidence}</p><p>{p.content}</p><small>{p.source}</small>{p.related?.map(m=><p key={m.id}>Memória relacionada (revisar): {m.content}</p>)}<p>{p.review_note}</p><button disabled={busy||p.state!=="pending"||!note.trim()} onClick={()=>{if(window.confirm("Aprovar e adicionar à memória sem substituir registros existentes?"))run("review",p.id,"approved");}}>Aprovar</button><button disabled={busy||p.state!=="pending"||!note.trim()} onClick={()=>run("review",p.id,"rejected")}>Rejeitar</button></article>)}</section>;
}
