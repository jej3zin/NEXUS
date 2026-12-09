import {useEffect,useRef,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {enduranceLabels,normalizeRunId,parseEnduranceRecord,type EnduranceRecord} from "./developerEndurance";

export function DeveloperEndurance(){
 const [input,setInput]=useState("");
 const [record,setRecord]=useState<EnduranceRecord|null>(null);
 const [busy,setBusy]=useState(false),[error,setError]=useState("");
 const sequence=useRef(0),pending=useRef(false);
 useEffect(()=>{
  function clear(){if(document.hidden){sequence.current++;setRecord(null);setError("");setBusy(false);}}
  document.addEventListener("visibilitychange",clear);
  return()=>{sequence.current++;document.removeEventListener("visibilitychange",clear);};
 },[]);
 async function lookup(){
  const id=normalizeRunId(input);
  if(!id||pending.current||document.hidden)return;
  const seq=++sequence.current;pending.current=true;setBusy(true);setError("");setRecord(null);
  try{
   const data=parseEnduranceRecord(await invoke<unknown>("backend_developer",{
    action:"endurance-detail",id,limit:null,offset:null,payload:null
   }),id);
   if(sequence.current===seq&&!document.hidden)setRecord(data);
  }catch{
   if(sequence.current===seq&&!document.hidden)setError("Registro indisponível, acesso revogado ou evidência inválida.");
  }finally{pending.current=false;if(sequence.current===seq)setBusy(false);}
 }
 return <article className="timeline-record" aria-label="Resistência G6">
  <h3>Resistência G6 — evidências registradas</h3>
  <p>Consulta histórica por identificador. Não comprova execução atual nem autoriza iniciar, recuperar ou certificar ensaios.</p>
  <form onSubmit={e=>{e.preventDefault();void lookup();}}>
   <label>Identificador do ensaio <input value={input} maxLength={36} disabled={busy} onChange={e=>{sequence.current++;setInput(e.target.value);setRecord(null);setError("");}} placeholder="UUID do ensaio"/></label>
   <button type="submit" disabled={busy||normalizeRunId(input)===null}>Consultar evidência</button>
  </form>
  {busy&&<p role="status">Consultando registro local…</p>}
  {error&&<p role="alert">{error}</p>}
  {record&&<div>
   <p role="status">{enduranceLabels[record.state]}</p>
   <p>Modo: {record.mode==="pilot"?"Piloto":record.mode}</p>
   <p>Commit: {record.release_sha}</p>
   {record.state==="outcome_unrecorded"&&<p>Não há resultado terminal. O estado vivo não foi verificado.</p>}
   {record.evidence&&<>
    <p>Duração registrada: {(record.evidence.elapsed_ms/1000).toLocaleString("pt-BR")} s</p>
    <p>Rodadas: {record.evidence.rounds} · Amostras: {record.evidence.samples} · Acertos: {record.evidence.exact_matches}</p>
    <p>Digest do resumo: {record.evidence_sha256}</p>
   </>}
   <p>Sem autorização de execução ou integração.</p>
  </div>}
 </article>;
}
