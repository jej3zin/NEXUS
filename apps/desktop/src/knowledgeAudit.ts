export const auditReasons = ["unknown_review_date","review_due","missing_reported_source","missing_reported_event_date","unknown_reported_status"] as const;
export type Reason = typeof auditReasons[number];
export type Choice = "previous"|"replacement"|"neutral";
export const validId = (v:unknown):v is string => typeof v==="string" && /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(v);
const digest = (v:unknown):v is string => typeof v==="string" && /^[0-9a-f]{64}$/.test(v);
const bounded = (v:unknown,n:number):v is string => typeof v==="string" && v.length<=n;
const count = (v:unknown,max=2000):v is number => typeof v==="number" && Number.isSafeInteger(v) && v>=0 && v<=max;
const choice = (v:unknown):v is Choice => v==="previous"||v==="replacement"||v==="neutral";
const object = (v:unknown):Record<string,unknown> => {if(!v||typeof v!=="object"||Array.isArray(v))throw new Error("Resposta inválida.");return v as Record<string,unknown>;};
export type Audit = {scanned:number;structured:number;generic:number;priority_count:number;variant_group_count:number;snapshot_limit:number;reason_counts:Record<Reason,number>;priorities:{id:string;reasons:Reason[]}[];variant_groups:{reported_record_id:string;record_count:number;distinct_projections:number;record_ids:string[]}[]};
export function checkAudit(value:unknown):Audit {
 const p=object(value);
 if(!count(p.scanned)||!count(p.structured,p.scanned)||!count(p.generic,p.scanned)||p.structured+p.generic!==p.scanned||!count(p.priority_count,p.structured)||!count(p.variant_group_count,p.structured)||p.snapshot_limit!==2000||p.verified!==false||p.network_used!==false||p.requires_human_review!==true)throw new Error("Auditoria inválida.");
 const reasons=object(p.reason_counts);
 if(auditReasons.some(r=>!count(reasons[r],p.structured as number)))throw new Error("Contagem inválida.");
 if(!Array.isArray(p.priorities)||p.priorities.length!==Math.min(p.priority_count,25)||!Array.isArray(p.variant_groups)||p.variant_groups.length!==Math.min(p.variant_group_count,25))throw new Error("Página de auditoria inválida.");
 const priorities=p.priorities.map(v=>{const r=object(v);if(!validId(r.id)||!Array.isArray(r.reasons)||!r.reasons.length||r.reasons.length>5||r.reasons.some(x=>!auditReasons.includes(x)))throw new Error("Prioridade inválida.");return {id:r.id,reasons:r.reasons as Reason[]};});
 const variant_groups=p.variant_groups.map(v=>{const r=object(v);if(!bounded(r.reported_record_id,100)||!count(r.record_count,p.structured as number)||!count(r.distinct_projections,r.record_count)||r.distinct_projections<2||!Array.isArray(r.record_ids)||r.record_ids.length!==Math.min(r.record_count,8)||!r.record_ids.every(validId)||r.status!=="compare_manually")throw new Error("Grupo inválido.");return {reported_record_id:r.reported_record_id,record_count:r.record_count,distinct_projections:r.distinct_projections,record_ids:r.record_ids as string[]};});
 return {scanned:p.scanned,structured:p.structured,generic:p.generic,priority_count:p.priority_count,variant_group_count:p.variant_group_count,snapshot_limit:2000,reason_counts:Object.fromEntries(auditReasons.map(r=>[r,reasons[r]])) as Record<Reason,number>,priorities,variant_groups};
}
export type Edge = {previous_id:string;replacement_id:string;note:string;recorded_at:string};
export type History = {record:{id:string;content:string;source:string;digest:string;reviewed_at:string};previous:Edge|null;replacement:Edge|null};
export function checkHistory(value:unknown,id:string):History {
 const p=object(value),r=object(p.record);
 if(!validId(id)||r.id!==id||!bounded(r.content,24000)||!bounded(r.source,128)||!digest(r.digest)||!bounded(r.reviewed_at,100)||p.verified!==false)throw new Error("Histórico inválido.");
 function edge(value:unknown,previous:boolean):Edge|null {
  if(value===null)return null;
  const e=object(value);
  if(!validId(e.previous_id)||!validId(e.replacement_id)||e.previous_id===e.replacement_id||(previous?e.replacement_id:e.previous_id)!==id||!digest(e.previous_digest)||!digest(e.replacement_digest)||(previous?e.replacement_digest:e.previous_digest)!==r.digest||!bounded(e.note,4000)||!bounded(e.recorded_at,100))throw new Error("Vínculo inválido.");
  return {previous_id:e.previous_id,replacement_id:e.replacement_id,note:e.note,recorded_at:e.recorded_at};
 }
 return {record:{id,content:r.content,source:r.source,digest:r.digest,reviewed_at:r.reviewed_at},previous:edge(p.previous,true),replacement:edge(p.replacement,false)};
}
export type PreferenceEvent = {revision:number;choice:Choice;note:string|null;recorded_at:string|null};
export type Preference = {previous_id:string;replacement_id:string;current:PreferenceEvent;events:PreferenceEvent[];next_before_revision:number|null};
export function checkPreference(value:unknown,edge:Edge):Preference {
 const p=object(value);
 if(p.previous_id!==edge.previous_id||p.replacement_id!==edge.replacement_id||p.verified!==false||!Array.isArray(p.events)||p.events.length>25)throw new Error("Preferência inválida.");
 function event(v:unknown):PreferenceEvent {const e=object(v);if(!count(e.revision,2147483646)||!choice(e.choice)||(e.revision===0?(e.choice!=="neutral"||e.note!==null||e.recorded_at!==null):(!bounded(e.note,4000)||!bounded(e.recorded_at,100))))throw new Error("Revisão inválida.");return {revision:e.revision,choice:e.choice,note:e.note as string|null,recorded_at:e.recorded_at as string|null};}
 const current=event(p.current),events=p.events.map(event);
 if(events.some((e,i)=>e.revision===0||e.revision>current.revision||(i>0&&e.revision>=events[i-1].revision))||!(p.next_before_revision===null||(events.length===25&&p.next_before_revision===events[24].revision)))throw new Error("Histórico de preferência inválido.");
 return {previous_id:edge.previous_id,replacement_id:edge.replacement_id,current,events,next_before_revision:p.next_before_revision as number|null};
}
