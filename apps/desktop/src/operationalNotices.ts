import {type Notice} from "./notifications";

const messages={
 database_needs_review:["error","Integridade do banco","O diagnóstico SQLite requer revisão. Confira a manutenção e as cópias verificadas."],
 database_unavailable:["error","Banco local indisponível","O banco não pôde ser verificado. Revise a manutenção local."],
 effective_ram_low:["warning","Pressão de memória","A reserva de RAM efetiva está baixa. Revise o uso de recursos."],
 disk_low:["warning","Armazenamento insuficiente","O espaço livre está abaixo do limite de observação. Revise o armazenamento."],
 system_tmp_low:["warning","Espaço temporário insuficiente","O espaço em /tmp está baixo. Revise os recursos locais."],
} as const;
type Signal=keyof typeof messages;
const prefix="operational:";
function validSignals(value:unknown):value is Signal[]{
 return Array.isArray(value)&&value.length<=Object.keys(messages).length&&
  value.every(x=>typeof x==="string"&&Object.hasOwn(messages,x))&&new Set(value).size===value.length;
}
export function mergeOperationalNotices(list:Notice[],raw:unknown,at:number):Notice[]{
 if(!raw||typeof raw!=="object")return list;
 const s=raw as {state?:unknown;active?:unknown;cleared?:unknown};
 if((s.state!=="observing"&&s.state!=="needs_review")||!validSignals(s.active)||!validSignals(s.cleared))return list;
 const active=s.active,cleared=s.cleared;
 if(active.some(x=>cleared.includes(x))||!Number.isFinite(at)||at<0)return list;
 let next=list.map(n=>{
  if(!n.resolved&&cleared.some(signal=>n.source===prefix+signal))
   return {...n,resolved:"Métrica normal na janela atual; causa não confirmada",dismissed:true};
  return n;
 });
 for(const signal of active){
  const source=prefix+signal;
  if(next.some(n=>n.source===source&&!n.resolved))continue;
  const [category,title,message]=messages[signal];
  let id=source+":"+at;
  let suffix=0;
  while(next.some(n=>n.id===id))id=source+":"+at+":"+(++suffix);
  next=[{id,source,category,title,message,at,critical:true},...next];
 }
 // Bound only resolved operational notices. Never prune other notice sources
 // or an unresolved incident as a side effect of the monitor.
 let resolved=0;
 next=next.filter(n=>!n.source?.startsWith(prefix)||!n.resolved||++resolved<=32);
 return next.length===list.length&&next.every((n,i)=>n===list[i])?list:next;
}
