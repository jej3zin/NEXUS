import React,{useRef,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {memoryChanged} from "./memoryChanged";
import {knowledgeAccept,validateKnowledgeFile,validatePreview,importSource, type ImportPreview,type ReviewPreview,type ImportRecord} from "./knowledgeImport";

function Records({records}:{records:ImportRecord[]}){
 return <div style={{maxHeight:"24rem",overflowY:"auto"}}>{records.map((r,i)=><details key={r.id??String(i)}>
  <summary>Registro {i+1}</summary><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{r.content}</pre>
  <small style={{overflowWrap:"anywhere"}}>SHA-256: {r.digest}</small>
 </details>)}</div>;
}
export function KnowledgeImportPanel(){
 const [file,setFile]=useState<File|null>(null);
 const [preview,setPreview]=useState<ImportPreview|null>(null);
 const [review,setReview]=useState<ReviewPreview|null>(null);
 const [source,setSource]=useState("");
 const [note,setNote]=useState("");
 const [busy,setBusy]=useState("");
 const [status,setStatus]=useState("");
 const [error,setError]=useState("");
 const working=useRef(false);
 const input=useRef<HTMLInputElement>(null);
 function select(next:File|null){
  if(working.current)return;
  setFile(null);setPreview(null);setReview(null);setStatus("");setError("");
  if(!next)return;
  try{validateKnowledgeFile(next);setFile(next);}catch(e){setError(e instanceof Error?e.message:"Arquivo inválido.");if(input.current)input.current.value="";}
 }
 async function run(label:string,operation:()=>Promise<void>){
  if(working.current)return;
  working.current=true;setBusy(label);setError("");setStatus("");
  try{await operation();}
  catch{setError("Operação não confirmada. Verifique o Guardian, o formato e os limites. Se o lote já foi enviado, consulte a revisão pendente antes de repetir.");}
  finally{working.current=false;setBusy("");}
 }
 async function send(action:"preview"|"stage"){
  if(!file||working.current)return;
  const kind=validateKnowledgeFile(file);
  const p=preview;
  if(action==="stage"&&(!p||!window.confirm("Enviar este lote revisado para a fila de propostas? Nenhum conhecimento será aprovado nesta etapa.")))return;
  await run(action==="preview"?"Preparando prévia…":"Enviando lote…",async()=>{
   if(action==="preview"){setPreview(null);setReview(null);}
   const data=Array.from(new Uint8Array(await file.arrayBuffer()));
   if(data.length!==file.size)throw new Error("Arquivo alterado");
   if(action==="preview"){
    const result=validatePreview(await invoke("backend_knowledge_import",{action,kind,data})) as ImportPreview;
    setPreview(result);setSource(importSource(kind,result.file_digest));
    setStatus(result.count+" registros na prévia. Nenhuma escrita realizada.");
   }else if(p){
    const batchSource=importSource(kind,p.file_digest);
    setSource(batchSource);setReview(null);
    const result=await invoke<{source:string;created:number;skipped:number}>("backend_knowledge_import",{action,kind,data,digest:p.digest,confirmed:true});
    if(result.source!==batchSource||!Number.isInteger(result.created)||!Number.isInteger(result.skipped)||result.created<0||result.skipped<0||result.created+result.skipped!==p.count)throw new Error("Resposta inesperada");
    setStatus(result.created+" propostas criadas; "+result.skipped+" repetidas ignoradas. Consulte a revisão do lote.");
   }
  });
 }
 async function loadReview(){
  if(!source||working.current)return;
  const selected=source.trim();
  await run("Consultando propostas…",async()=>{
   setReview(null);
   const result=validatePreview(await invoke("backend_knowledge_import",{action:"review",source:selected}),selected) as ReviewPreview;
   setReview(result);setStatus(result.count+" propostas pendentes.");
  });
 }
 async function approve(){
  const p=review;
  if(!p?.count||!note.trim()||working.current||!window.confirm("Aprovar os "+p.count+" registros desta prévia? A aprovação é local e não verifica a veracidade das fontes."))return;
  await run("Aprovando lote…",async()=>{
   setReview(null);
   const result=await invoke<{source:string;approved:number}>("backend_knowledge_import",{action:"approve",source:p.source,digest:p.digest,note:note.trim(),confirmed:true});
   if(result.source!==p.source||result.approved!==p.count)throw new Error("Resposta inesperada");
   memoryChanged();setNote("");setStatus(result.approved+" conhecimentos aprovados.");
  });
 }
 return <article>
  <h3>Importar conhecimentos</h3>
  <p>TXT, JSON, JSONL, CSV, XML e SQLite sem WAL. Até 8 MiB e 100 registros por lote. A prévia não altera a memória; os registros são dados, não instruções.</p>
  <label>Arquivo <input ref={input} type="file" accept={knowledgeAccept} disabled={!!busy} onChange={e=>select(e.target.files?.[0]??null)}/></label>
  {file&&<p>{file.name} — {file.size.toLocaleString("pt-BR")} bytes</p>}
  <button disabled={!!busy||!file} onClick={()=>void send("preview")}>Gerar prévia</button>
  <button disabled={!!busy} onClick={()=>{select(null);setSource("");setNote("");if(input.current)input.current.value="";}}>Limpar seleção</button>
  {preview&&<div><p>{preview.count} registros. Examine os conteúdos antes de enviar.</p><Records records={preview.records}/><button disabled={!!busy||!preview.count} onClick={()=>void send("stage")}>Enviar para revisão</button></div>}
  <h4>Revisar ou retomar lote pendente</h4>
  <label>Identificador do lote <input maxLength={128} value={source} disabled={!!busy} onChange={e=>{setSource(e.target.value);setReview(null);}}/></label>
  <button disabled={!!busy||!source.trim()} onClick={()=>void loadReview()}>Consultar revisão</button>
  {review&&<div><p>{review.count} propostas pendentes. Examine todas antes de aprovar.</p><Records records={review.records}/><label>Justificativa <textarea maxLength={2000} disabled={!!busy} value={note} onChange={e=>setNote(e.target.value)}/></label><button disabled={!!busy||!review.count||!note.trim()} onClick={()=>void approve()}>Aprovar lote</button></div>}
  <p role="status" aria-live="polite">{busy||status}</p><p role="alert">{error}</p>
 </article>;
}
