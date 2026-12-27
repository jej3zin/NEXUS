export const PAGE_SIZE = 20;
export type Kind = "issue" | "review" | "release";
export type State = "draft" | "open" | "changes_requested" | "approved" | "closed";
export type Change = "open" | "comment" | "request_changes" | "reopen";
export type Priority = "low" | "normal" | "high" | "critical";
export type IssueMetadata = {priority:Priority;revision:string;commit_links:{workspace:string;commit_sha:string}[]};
export type RecordRow = {id:string;kind:Kind;title:string;body:string;state:State;created_at:string;workspace:string|null;base_sha:string|null;head_sha:string|null;issue:IssueMetadata|null};
export type HistoryRow = {id:string;record_id:string;event:string;created_at:string};
export type RunRow = {id:string;workspace:string;commit_sha:string;manifest:string;state:string;started_at:string;duration_ms:number|null;exit_code:number|null;log_sha256:string|null};
export type RunDetail = RunRow & {log:string|null;log_integrity_verified:boolean};
export type Page<T> = {items:T[];offset:number;limit:number;has_more:boolean};
const kinds = ["issue","review","release"];
const states = ["draft","open","changes_requested","approved","closed"];
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
function object(value:unknown): Record<string,unknown> {
 if(!value || typeof value!=="object" || Array.isArray(value)) throw Error("Invalid Developer response");
 return value as Record<string,unknown>;
}
function validText(v:unknown):v is string {return typeof v==="string";}
function nullableText(v:unknown){return v===null||validText(v);}
function nullableNumber(v:unknown){return v===null||(typeof v==="number"&&Number.isFinite(v));}
function validId(v:unknown){return validText(v)&&uuid.test(v);}
export function envelope(value:unknown){const row=object(value);if(row.authorization_to_execute!==false)throw Error("Invalid Developer authority");return row;}
export function parseRecord(v:unknown):RecordRow {
 const r=object(v);
 if(!validId(r.id)||!kinds.includes(String(r.kind))||typeof r.kind!=="string"||!states.includes(String(r.state))||typeof r.state!=="string"||![r.title,r.body,r.created_at].every(validText)||![r.workspace,r.base_sha,r.head_sha].every(nullableText))throw Error("Invalid Developer record");
 if(r.kind==="issue"){
  const issue=object(r.issue);
  if(!["low","normal","high","critical"].includes(String(issue.priority))||typeof issue.priority!=="string"||typeof issue.revision!=="string"||!/^[0-9a-f]{64}$/.test(issue.revision)||!Array.isArray(issue.commit_links)||issue.commit_links.length>30)throw Error("Invalid issue metadata");
  for(const item of issue.commit_links){const link=object(item);if(typeof link.workspace!=="string"||! /^[A-Za-z0-9_-]{1,64}$/.test(link.workspace)||typeof link.commit_sha!=="string"||! /^[0-9a-f]{40}$/.test(link.commit_sha))throw Error("Invalid issue link");}
 }else if(r.issue!==null)throw Error("Unexpected issue metadata");
 return r as RecordRow;
}
export function parseHistory(v:unknown):HistoryRow {
 const r=object(v);if(!validId(r.id)||!validId(r.record_id)||![r.event,r.created_at].every(validText))throw Error("Invalid Developer history");return r as HistoryRow;
}
export function parseRun(v:unknown):RunRow {
 const r=object(v);if(!validId(r.id)||![r.workspace,r.commit_sha,r.manifest,r.state,r.started_at].every(validText)||!nullableNumber(r.duration_ms)||!nullableNumber(r.exit_code)||!nullableText(r.log_sha256))throw Error("Invalid Developer run");return r as RunRow;
}
export function parseDetail(v:unknown, id:string):RunDetail {
 const r=envelope(v);parseRun(r);
 if(r.id!==id||!nullableText(r.log)||typeof r.log_integrity_verified!=="boolean"||(r.log!==null&&(r.log_integrity_verified!==true||typeof r.log_sha256!=="string"||!/^[0-9a-f]{64}$/.test(r.log_sha256)))||(r.log===null&&(r.log_integrity_verified||r.log_sha256!==null)))throw Error("Invalid Developer log evidence");
 return r as RunDetail;
}
export function parsePage<T>(v:unknown,offset:number,parse:(value:unknown)=>T):Page<T>{
 const r=envelope(v);
 if(!Array.isArray(r.items)||r.items.length>PAGE_SIZE||r.limit!==PAGE_SIZE||r.offset!==offset||typeof r.has_more!=="boolean")throw Error("Invalid Developer page");
 return {items:r.items.map(parse),offset,limit:PAGE_SIZE,has_more:r.has_more};
}
export function allowedChanges(r:Pick<RecordRow,"kind"|"state">):Change[]{
 const changes:Change[]=["comment"];
 if(r.state==="draft")changes.push("open");
 if(r.kind==="review"&&r.state==="open")changes.push("request_changes");
 if(r.state==="changes_requested"||(r.kind==="issue"&&r.state==="closed"))changes.push("reopen");
 return changes;
}

/** Explicit local issue draft; never an execution request. */
export function developerDraft(title:string,body:string){
 const cleanTitle=title.trim();
 if(!cleanTitle||cleanTitle.length>200||!body.trim()||body.length>16000)throw Error("Invalid Developer draft");
 return {kind:"issue" as const,title:cleanTitle,body};
}
export function parseDraftReceipt(value:unknown):string{
 const row=envelope(value);
 if(typeof row.id!=="string"||!validId(row.id)||row.state!=="draft")throw Error("Unconfirmed Developer draft");
 return row.id;
}

/** A guarded record snapshot, not an execution receipt. */
export type TaskHistory = {record:{id:string;kind:"issue";title:string;state:State};page:Page<HistoryRow>};
export function parseTaskHistory(value:unknown,id:string):TaskHistory {
 const root=envelope(value),record=object(root.record),page=parsePage(root,0,parseHistory);
 if(!validId(id)||record.id!==id||record.kind!=="issue"||!validText(record.title)||
    record.title.length>200||typeof record.state!=="string"||!states.includes(record.state)||
    page.items.some(item=>item.record_id!==id))throw Error("Invalid Developer task snapshot");
 return {record:record as TaskHistory["record"],page};
}
