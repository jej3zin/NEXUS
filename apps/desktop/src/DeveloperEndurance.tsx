import {useEffect,useRef,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {enduranceLabels,normalizeRunId,parseEnduranceRecord,parseEndurancePage,reviewRecords,parseReservationObservation,type ReservationObservation,type EndurancePage,type EnduranceRecord} from "./developerEndurance";

export function DeveloperEndurance(){
 const [input,setInput]=useState("");
 const [reservation,setReservation]=useState<ReservationObservation|null>(null);
 const [reservationError,setReservationError]=useState(false);
 useEffect(()=>{
  let active=true,pending=false,revision=0;
  async function observe(){
   if(!active||pending||document.hidden)return;
   pending=true;const seq=++revision;
   const valid=()=>active&&seq===revision&&!document.hidden;
   try{
    const next=parseReservationObservation(await invoke<unknown>("backend_developer",{
     action:"endurance-reservation",id:null,limit:null,offset:null,payload:null
    }));
    if(valid()){
     setReservation(previous=>previous?.state===next.state&&previous.run_id===next.run_id?previous:next);
     setReservationError(false);
    }
   }catch{
    if(valid()){setReservation(null);setReservationError(true);}
   }finally{pending=false;}
  }
  function visibility(){
   if(document.hidden){revision++;setReservation(null);setReservationError(false);}
   else void observe();
  }
  void observe();const timer=window.setInterval(()=>void observe(),15000);
  document.addEventListener("visibilitychange",visibility);
  return()=>{active=false;revision++;clearInterval(timer);document.removeEventListener("visibilitychange",visibility);};
 },[]);
 const [page,setPage]=useState<EndurancePage|null>(null),[listError,setListError]=useState("");
 useEffect(()=>{
  let active=true, pending=false, revision=0;
  async function poll(){
   if(!active||pending||document.hidden)return;
   pending=true;const seq=++revision;
   try{
    const result=parseEndurancePage(await invoke<unknown>("backend_developer",{
     action:"endurance-list",id:null,limit:null,offset:null,payload:null
    }));
    if(active&&revision===seq&&!document.hidden){setPage(result);setListError("");}
   }catch{
    if(active&&revision===seq&&!document.hidden){sequence.current++;setBusy(false);setPage(null);setRecord(null);setListError("Histórico G6 indisponível ou acesso revogado.");}
   }finally{pending=false;}
  }
  function visibility(){
   if(document.hidden){revision++;setPage(null);setListError("");}
   else void poll();
  }
  void poll();const timer=window.setInterval(()=>void poll(),15000);
  document.addEventListener("visibilitychange",visibility);
  return()=>{active=false;revision++;clearInterval(timer);document.removeEventListener("visibilitychange",visibility);};
 },[]);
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
  <p>Últimos 20 registros, atualizados a cada 15 segundos enquanto esta área estiver visível. Histórico não comprova execução atual nem autoriza iniciar, recuperar ou certificar ensaios.</p>
  {reservationError&&<p role="status">Diagnóstico da reserva indisponível. Estado atual não verificado.</p>}
  {reservation?.state==="lease_busy"&&<p role="status">Reserva ocupada. A execução atual não foi confirmada.</p>}
  {reservation?.state==="no_marker_observed"&&<p>Sem marcador de recuperação observado na última consulta.</p>}
  {reservation?.state==="recovery_pending"&&<div role="alert" key={reservation.run_id}>
   <p>Reserva G6 aguardando recuperação. A inferência protegida continua bloqueada até confirmação independente da limpeza.</p>
   <p>Ensaio: {reservation.run_id}. A necessidade de intervenção humana ainda não foi determinada.</p>
  </div>}
  {listError&&<p role="alert">{listError}</p>}
  {page&&<>
   {reviewRecords(page).length>0&&<p role="status">{reviewRecords(page).length} registro(s) de falha ou interrupção para revisão. A necessidade de intervenção não foi verificada.</p>}
   {page.items.length===0?<p>Nenhum ensaio registrado.</p>:<ul className="task-list">
    {page.items.map(item=><li key={item.run_id}><button type="button" disabled={busy} onClick={()=>{
     sequence.current++;setInput(normalizeRunId(item.run_id)??"");setRecord(null);setError("");
    }}>{item.mode==="pilot"?"Piloto":item.mode} · {enduranceLabels[item.state]} · {item.release_sha.slice(0,12)}</button></li>)}
   </ul>}
   {page.has_more&&<p>Há registros anteriores. Consulte-os pelo identificador.</p>}
  </>}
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
