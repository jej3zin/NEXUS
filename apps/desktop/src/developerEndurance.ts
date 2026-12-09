import {envelope} from "./developerMetadata";

const hex = (value:unknown, length:number):value is string =>
 typeof value==="string" && value.length===length && /^[0-9a-f]+$/.test(value);
const integer = (value:unknown):value is number =>
 typeof value==="number" && Number.isSafeInteger(value) && value>=0;
const modes = ["pilot","8h","72h"] as const;
type Mode = typeof modes[number];
type Evidence = {elapsed_ms:number;rounds:number;samples:number;exact_matches:number};
export type EnduranceRecord = {
 run_id:string;release_sha:string;mode:Mode;
 state:"outcome_unrecorded"|"completed"|"failed"|"interrupted"|"cancelled";
 evidence:Evidence|null;evidence_sha256:string|null;
};
export function normalizeRunId(value:string):string|null {
 const input=value.trim().toLowerCase();
 const compact=/^[0-9a-f]{32}$/.test(input)?input:
  /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(input)?input.replaceAll("-",""):null;
 return compact===null?null:compact.replace(/^(.{8})(.{4})(.{4})(.{4})(.{12})$/,"$1-$2-$3-$4-$5");
}
export function parseEnduranceRecord(value:unknown,id:string):EnduranceRecord {
 const r=envelope(value);
 if(!hex(r.run_id,32)||normalizeRunId(r.run_id)!==id||!hex(r.release_sha,40)||
    typeof r.mode!=="string"||!modes.includes(r.mode as Mode)||
    r.integration_allowed!==false||r.live_status_verified!==false||
    typeof r.state!=="string"||!["outcome_unrecorded","completed","failed","interrupted","cancelled"].includes(r.state))
  throw Error("Invalid G6 record");
 // Nanosecond wall-clock timestamps are not safe JS integers; they are
 // deliberately not used to infer elapsed time or live state.
 if(r.state==="completed"){
  if(!hex(r.evidence_sha256,64)||!r.evidence||typeof r.evidence!=="object"||Array.isArray(r.evidence))throw Error("Invalid G6 evidence");
  const e=r.evidence as Record<string,unknown>;
  const [minimum,rounds,maximum]=r.mode==="pilot"?[0,3,900000]:r.mode==="8h"?[28800000,120,36000000]:[259200000,1080,324000000];
  if(e.protocol!=="g6-v1"||e.run_id!==r.run_id||e.release_sha!==r.release_sha||e.mode!==r.mode||
     e.integration_allowed!==false||e.state!=="observations_validated"||
     typeof e.scope!=="string"||!/^g6-v1:[0-9a-f]{64}$/.test(e.scope)||
     !integer(e.elapsed_ms)||e.elapsed_ms<minimum||e.elapsed_ms>maximum||
     !integer(e.rounds)||e.rounds<rounds||(r.mode==="pilot"&&e.rounds!==3)||
     !integer(e.samples)||e.samples<e.rounds||!integer(e.exact_matches)||e.exact_matches!==3*e.rounds)
   throw Error("Invalid G6 observations");
  return {run_id:r.run_id,release_sha:r.release_sha,mode:r.mode as Mode,state:"completed",
          evidence:{elapsed_ms:e.elapsed_ms,rounds:e.rounds,samples:e.samples,exact_matches:e.exact_matches},
          evidence_sha256:r.evidence_sha256};
 }
 if(r.evidence!==null||r.evidence_sha256!==null)throw Error("Unexpected G6 completion evidence");
 return {run_id:r.run_id,release_sha:r.release_sha,mode:r.mode as Mode,state:r.state as EnduranceRecord["state"],evidence:null,evidence_sha256:null};
}
export const enduranceLabels:Record<EnduranceRecord["state"],string>={
 outcome_unrecorded:"Resultado ainda não registrado",
 completed:"Observações registradas e validadas",
 failed:"Falha registrada",
 interrupted:"Interrupção registrada",
 cancelled:"Cancelamento registrado",
};


export type EndurancePage = {items:EnduranceRecord[];has_more:boolean};
export function parseEndurancePage(value:unknown):EndurancePage {
 const page=envelope(value);
 if(page.integration_allowed!==false||page.live_status_verified!==false||
    typeof page.has_more!=="boolean"||!Array.isArray(page.items)||page.items.length>20||
    (page.has_more&&page.items.length!==20))throw Error("Invalid G6 discovery");
 const seen=new Set<string>();
 const items=page.items.map(value=>{
  const row=envelope(value);
  if(!hex(row.run_id,32)||seen.has(row.run_id))throw Error("Invalid G6 list identity");
  seen.add(row.run_id);
  const id=normalizeRunId(row.run_id);
  if(id===null)throw Error("Invalid G6 list identity");
  return parseEnduranceRecord(row,id);
 });
 return {items,has_more:page.has_more};
}

// A historical interruption or failure deserves review, but does not by
// itself prove that an intervention is required or a service is still live.
export function reviewRecords(page:EndurancePage):EnduranceRecord[]{
 return page.items.filter(item=>item.state==="failed"||item.state==="interrupted");
}


export type ReservationObservation =
 {state:"no_marker_observed"|"lease_busy";run_id:null} |
 {state:"recovery_pending";run_id:string};

export function parseReservationObservation(value:unknown):ReservationObservation {
 const r=envelope(value);
 if(r.integration_allowed!==false||r.live_status_verified!==false||
    r.intervention_required!==null)throw Error("Invalid G6 reservation authority");
 if(r.state==="recovery_pending"&&hex(r.run_id,32))
  return {state:r.state,run_id:r.run_id};
 if((r.state==="no_marker_observed"||r.state==="lease_busy")&&r.run_id===null)
  return {state:r.state,run_id:null};
 throw Error("Invalid G6 reservation observation");
}
