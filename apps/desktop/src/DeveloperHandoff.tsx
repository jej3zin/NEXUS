import {useRef,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {developerDraft,parseDraftReceipt} from "./developerMetadata";

export function DeveloperHandoff({source,onClose,onCreated}:{source:string;onClose:()=>void;onCreated:(id:string)=>void}){
 const [title,setTitle]=useState(()=>source.trim().split(/\r?\n/)[0].slice(0,200));
 const [body,setBody]=useState(()=>source.slice(0,16000));
 const [phase,setPhase]=useState<"review"|"busy"|"created"|"unconfirmed">("review");
 const [recordId,setRecordId]=useState("");
 const submitted=useRef(false);
 const valid=!!title.trim()&&title.length<=200&&!!body.trim()&&body.length<=16000;
 async function create(){
  if(submitted.current||phase!=="review"||!valid)return;
  const payload=developerDraft(title,body);
  submitted.current=true;setPhase("busy");
  try{
   const receipt=await invoke<unknown>("backend_developer",{action:"create",id:null,limit:null,offset:null,payload});
   const id=parseDraftReceipt(receipt);setRecordId(id);setPhase("created");onCreated(id);
  }catch{
   // A timed-out write may already have committed. Never retry automatically.
   setPhase("unconfirmed");
  }
 }
 return <section className="chat-settings-fields" aria-label="Rascunho para Developer">
  <h3>Rascunho para Developer</h3>
  <p>Revise o texto selecionado. Apenas estes campos serão gravados como uma issue local em estado rascunho. Sem anexos, histórico, execução, instalação ou merge.</p>
  {source.length>16000&&<p role="status">O texto original excede 16.000 caracteres. Revise o trecho antes de confirmar.</p>}
  <label>Título <input aria-label="Título do rascunho Developer" value={title} maxLength={200} disabled={phase!=="review"} onChange={e=>setTitle(e.target.value)}/></label>
  <label>Descrição e critérios de aceitação <textarea aria-label="Descrição do rascunho Developer" rows={5} maxLength={16000} value={body} disabled={phase!=="review"} onChange={e=>setBody(e.target.value)}/></label>
  {phase==="review"&&<button type="button" disabled={!valid} onClick={()=>void create()}>Confirmar criação de rascunho</button>}
  {phase==="busy"&&<p role="status">Registrando rascunho local…</p>}
  {phase==="created"&&<p role="status">Rascunho criado. ID: {recordId}. Acompanhe nesta conversa ou em Órbita Operacional &gt; Developer. Nenhuma execução autorizada.</p>}
  {phase==="unconfirmed"&&<p role="alert">Gravação negada ou não confirmada. Confira os registros em Órbita Operacional &gt; Developer antes de tentar novamente. Nenhuma nova execução foi solicitada.</p>}
  <button type="button" disabled={phase==="busy"} onClick={onClose}>{phase==="review"?"Cancelar rascunho":"Fechar revisão"}</button>
 </section>;
}
