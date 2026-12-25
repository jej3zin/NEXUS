import React,{useRef,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {memoryChanged} from "./memoryChanged";
import {knowledgeAccept,knowledgeKind,validateKnowledgeFile,validatePreview,importSource, type ImportPreview,type ReviewPreview,type ImportRecord} from "./knowledgeImport";

import {identifyFile,transferKnowledge,type UploadStatus,type TransferCall} from "./knowledgeTransfer";
import {canPage,legacyLimit,checkPage,pageSource,type PageInfo} from "./knowledgePaged";
const uploadCall:TransferCall=(action,args)=>invoke("backend_knowledge_upload",{action,...args});

function Records({records}:{records:ImportRecord[]}){
 return <div style={{maxHeight:"24rem",overflowY:"auto"}}>{records.map((r,i)=><details key={r.id??String(i)}>
  <summary>Registro {i+1}</summary><pre style={{whiteSpace:"pre-wrap",overflowWrap:"anywhere"}}>{r.content}</pre>
  <small style={{overflowWrap:"anywhere"}}>SHA-256: {r.digest}</small>
 </details>)}</div>;
}
export function KnowledgeImportPanel(){
 const [file,setFile]=useState<File|null>(null);
 const [upload,setUpload]=useState<UploadStatus|null>(null);
 const [paged,setPaged]=useState(false);
 const [pageInfo,setPageInfo]=useState<PageInfo|null>(null);
 const pauseRequested=useRef(false);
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
  if(working.current||upload)return;
  setFile(null);setPreview(null);setReview(null);setSource("");setNote("");setPageInfo(null);setPaged(false);setStatus("");setError("");
  if(!next)return;
  try{const mode=next.size>legacyLimit;validateKnowledgeFile(next,mode);setPaged(mode);setFile(next);}catch(e){setError(e instanceof Error?e.message:"Arquivo inválido.");if(input.current)input.current.value="";}
 }
 async function run(label:string,operation:()=>Promise<void>){
  if(working.current)return;
  working.current=true;setBusy(label);setError("");setStatus("");
  try{await operation();}
  catch{setError("Operação não confirmada. Verifique o Guardian, o formato e os limites. Se o lote já foi enviado, consulte a revisão pendente antes de repetir.");}
  finally{working.current=false;setBusy("");}
 }
 async function send(action:"preview"|"stage",requestedPage=pageInfo?.page??0){
  if(!file||working.current)return;
  const kind=validateKnowledgeFile(file,paged);
  const p=preview;
  if(action==="stage"&&(!p||!upload?.complete||p.file_digest!==upload.file_digest||(upload.paged&&!pageInfo)||!window.confirm("Enviar este lote revisado para a fila de propostas? Nenhum conhecimento será aprovado nesta etapa.")))return;
  pauseRequested.current=false;
  await run(action==="preview"?"Transferindo arquivo…":"Enviando lote…",async()=>{
   if(action==="preview"){
    setPreview(null);setReview(null);setSource("");setNote("");
    const identity=upload??await identifyFile(file,kind,paged);
    const receipt=await transferKnowledge(file,identity,uploadCall,upload,setUpload,()=>pauseRequested.current);
    if(!receipt.complete||pauseRequested.current){
     setStatus("Transferência pausada. Retome enquanto a sessão estiver disponível.");
     return;
    }
    setBusy("Verificando prévia…");
    const raw=await uploadCall(receipt.paged?"page-preview":"preview",{uploadId:receipt.upload_id,...(receipt.paged?{page:requestedPage}:{})});
    const result=validatePreview(raw) as ImportPreview;
    if(result.file_digest!==receipt.file_digest)throw new Error("Identidade da prévia alterada");
    const info=receipt.paged?checkPage(raw,kind,receipt.file_digest,requestedPage):null;
    setPageInfo(info);setPreview(result);setSource(info?.source??importSource(kind,result.file_digest));
    setStatus(result.count+" registros na prévia. Nenhuma escrita de conhecimento realizada.");
   }else if(p&&upload){
    const batchSource=upload.paged&&pageInfo?pageSource(kind,p.file_digest,pageInfo.page):importSource(kind,p.file_digest);
    setSource(batchSource);setReview(null);setNote("");
    const result=await uploadCall(upload.paged?"page-stage":"stage",{uploadId:upload.upload_id,digest:p.digest,confirmed:true,...(upload.paged?{page:pageInfo?.page}:{})}) as {source:string;created:number;skipped:number};
    if(result.source!==batchSource||!Number.isInteger(result.created)||!Number.isInteger(result.skipped)||result.created<0||result.skipped<0||result.created+result.skipped!==p.count)throw new Error("Resposta inesperada");
    setPreview(null);
    setStatus(result.created+" propostas criadas; "+result.skipped+" repetidas ignoradas. Consulte a revisão do lote.");
   }
  });
 }
 async function discard(){
  if(!upload||working.current||!window.confirm("Descartar a transferência temporária? Propostas já registradas não serão apagadas."))return;
  await run("Descartando transferência…",async()=>{
   const result=await uploadCall("discard",{uploadId:upload.upload_id}) as {discarded?:boolean};
   if(result.discarded!==true)throw new Error("Descarte não confirmado");
   setUpload(null);setPreview(null);setPageInfo(null);setStatus("Transferência descartada. Propostas existentes preservadas.");
  });
 }
 async function loadReview(){
  if(!source||working.current)return;
  const selected=source.trim();
  await run("Consultando propostas…",async()=>{
   setReview(null);setNote("");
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
  <p>TXT e JSONL: até 64 MiB no modo paginado, até 10.000 registros. JSON, CSV, XML e SQLite sem WAL: até 8 MiB. Até 100 registros por lote. A prévia não altera a memória; os registros são dados, não instruções.</p>
  <label>Arquivo <input ref={input} type="file" accept={knowledgeAccept} disabled={!!busy||!!upload} onChange={e=>select(e.target.files?.[0]??null)}/></label>
  {file&&canPage(knowledgeKind(file.name)??"")&&<label><input type="checkbox" checked={paged} disabled={!!busy||!!upload||file.size>legacyLimit} onChange={e=>{setPaged(e.target.checked);setPreview(null);setPageInfo(null);}}/> Importação paginada (revisão por lote)</label>}
  {file&&<p>{file.name} — {file.size.toLocaleString("pt-BR")} bytes</p>}
  {upload&&<div><progress aria-label="Bytes confirmados" max={upload.size} value={upload.received}/><p>{upload.received.toLocaleString("pt-BR")} / {upload.size.toLocaleString("pt-BR")} bytes confirmados. {upload.complete?"Recebimento completo; a prévia confere o SHA-256.":"Transferência temporária nesta sessão."}</p></div>}
  <button disabled={!!busy||!file} onClick={()=>void send("preview")}>{upload&&!upload.complete?"Retomar transferência":"Gerar prévia"}</button>
  {busy==="Transferindo arquivo…"&&<button onClick={()=>{pauseRequested.current=true;setBusy("Pausando após o bloco atual…");}}>Pausar transferência</button>}
  {upload&&<button disabled={!!busy} onClick={()=>void discard()}>Descartar transferência</button>}
  {upload&&<button disabled={!!busy} onClick={()=>{if(window.confirm("Esquecer a sessão na interface? Isso não confirma descarte no backend. Dados temporários expiram após 15 minutos de inatividade, sujeitos à limpeza periódica do backend.")){setUpload(null);setPreview(null);setPageInfo(null);setStatus("Sessão esquecida apenas na interface.");}}}>Esquecer sessão local</button>}
  <button disabled={!!busy||!!upload} onClick={()=>{select(null);setSource("");setNote("");if(input.current)input.current.value="";}}>Limpar seleção</button>
  {pageInfo&&upload?.paged&&<div><p>Página {pageInfo.page+1} de {Math.ceil(pageInfo.total_records/100)} · {pageInfo.total_records} registros no arquivo. Cada lote exige revisão independente.</p>
  <button disabled={!!busy||pageInfo.page===0} onClick={()=>void send("preview",pageInfo.page-1)}>Página anterior</button>
  <button disabled={!!busy||pageInfo.next_page===null} onClick={()=>void send("preview",pageInfo.next_page??0)}>Próxima página</button></div>}
  {preview&&<div><p>{preview.count} registros. Examine os conteúdos antes de enviar.</p><Records records={preview.records}/><button disabled={!!busy||!preview.count||!upload?.complete} onClick={()=>void send("stage")}>Enviar para revisão</button></div>}
  <h4>Revisar ou retomar lote pendente</h4>
  <label>Identificador do lote <input maxLength={128} value={source} disabled={!!busy} onChange={e=>{setSource(e.target.value);setReview(null);setNote("");}}/></label>
  <button disabled={!!busy||!source.trim()} onClick={()=>void loadReview()}>Consultar revisão</button>
  {review&&<div><p>{review.count} propostas pendentes. Examine todas antes de aprovar.</p><Records records={review.records}/><label>Justificativa <textarea maxLength={2000} disabled={!!busy} value={note} onChange={e=>setNote(e.target.value)}/></label><button disabled={!!busy||!review.count||!note.trim()} onClick={()=>void approve()}>Aprovar lote</button></div>}
  <p role="status" aria-live="polite">{busy||status}</p><p role="alert">{error}</p>
 </article>;
}
