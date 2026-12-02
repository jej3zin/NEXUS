import type {Notice} from "./notifications";

const key="nexus.startup.seen.v1";
const uuid=/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const revision=/^(?:[0-9a-f]{40}|[0-9a-f]{64})$/;
const names=["integrity","backend","frontend","desktop","integration","security"] as const;
const labels={passed:"Aprovada",failed:"Falhou",incomplete:"Incompleta",blocked:"Bloqueada",cancelled:"Cancelada"} as const;
const categories={passed:"success",failed:"error",incomplete:"warning",blocked:"warning",cancelled:"info"} as const;
const week=7*24*60*60*1000;

export function readStartupSeen(): string[]{
 try{const values:unknown=JSON.parse(localStorage.getItem(key)??"[]");return Array.isArray(values)?values.filter((x):x is string=>typeof x==="string"&&uuid.test(x)).slice(-100):[];}catch{return [];}
}
export function saveStartupSeen(seen:string[]){try{localStorage.setItem(key,JSON.stringify(seen.slice(-100)));}catch{/* session only */}}

export function startupNotices(value:unknown, previous:string[], now=Date.now()): {notices:Notice[];seen:string[]}{
 const seen=new Set(previous.slice(-100)), notices:Notice[]=[];
 if(!Array.isArray(value)||value.length>20)return {notices,seen:[...seen]};
 const rows: {session:string;revision:string;state:keyof typeof labels;ended:number;started:number;passed:number;failed:number}[]=[];
 for(const row of value){
  if(!row||typeof row!=="object"||typeof row.session!=="string"||!uuid.test(row.session)||typeof row.revision!=="string"||!revision.test(row.revision)||typeof row.state!=="string"||!Object.hasOwn(labels,row.state)||typeof row.started!=="string"||typeof row.ended!=="string"||!row.checks||typeof row.checks!=="object"||Array.isArray(row.checks))continue;
  const started=Date.parse(row.started),ended=Date.parse(row.ended);
  if(!Number.isFinite(started)||!Number.isFinite(ended)||started>ended||ended>now||ended<now-week)continue;
  const entries=Object.entries(row.checks);
  if(entries.some(([k,v])=>!(names as readonly string[]).includes(k)||!["passed","failed","unavailable"].includes(v as string)))continue;
  const passed=entries.filter(([,v])=>v==="passed").length,failed=entries.filter(([,v])=>v==="failed").length;
  const state=row.state as keyof typeof labels;
  if((failed>0)!==(state==="failed")||(state==="passed"&&passed!==names.length)||(state==="incomplete"&&passed===names.length))continue;
  rows.push({session:row.session,revision:row.revision,state,ended,started,passed,failed});
 }
 rows.sort((a,b)=>a.ended-b.ended||a.session.localeCompare(b.session));
 for(const row of rows){
  if(seen.has(row.session))continue;
  seen.add(row.session);
  const id="selfdev:"+row.session;
  notices.push({id,category:categories[row.state],title:"Autovalidação — "+labels[row.state],message:`Revisão ${row.revision.slice(0,12)} · ${row.passed}/6 verificações aprovadas · ${row.failed} falhas · ${Math.round((row.ended-row.started)/1000)} s. Consulte Ecos do Tempo.`,at:now-row.ended<=600000?now:row.ended,source:id});
 }
 return {notices,seen:[...seen].slice(-100)};
}
