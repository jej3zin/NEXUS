import type {Dot} from "./unifiedCapabilities";
/** Presentation-only observation; no task creation, inference, storage or authorization. */
export type DotPhase="unknown"|"awaiting"|"working"|"completed"|"unconfirmed";
export type DotTicket=Readonly<{id:string;reference:string;serial:number}>;
type Observation=Readonly<{ticket:DotTicket;phase:DotPhase}>;
const listeners=new Set<()=>void>();
let sequence=0;
let snapshot:ReadonlyMap<string,Observation>=new Map();
const reference=(dot:Dot)=>JSON.stringify([dot.id,dot.label,dot.agent,dot.provider,dot.model,dot.skill]);
function publish(next:ReadonlyMap<string,Observation>){snapshot=next;for(const listener of listeners){try{listener();}catch{/* visual subscriber cannot alter execution */}}}
export function subscribeDotActivity(listener:()=>void){listeners.add(listener);return()=>{listeners.delete(listener);};}
export function readDotActivity(){return snapshot;}
export function beginDotOperation(dot:Dot,phase:"awaiting"|"working"):DotTicket{
 const ticket=Object.freeze({id:dot.id,reference:reference(dot),serial:++sequence});
 const next=new Map(snapshot);next.delete(dot.id);next.set(dot.id,{ticket,phase});
 while(next.size>24){const first=next.keys().next();if(first.done)break;next.delete(first.value);}
 publish(next);return ticket;
}
export function finishDotOperation(ticket:DotTicket,phase:"unknown"|"completed"|"unconfirmed"){
 const current=snapshot.get(ticket.id);
 if(current?.ticket!==ticket)return;
 const next=new Map(snapshot);if(phase==="unknown")next.delete(ticket.id);else next.set(ticket.id,{ticket,phase});
 publish(next);
}
export function observedDotPhase(dot:Dot,value=readDotActivity()):DotPhase{
 const current=value.get(dot.id);
 return current?.ticket.reference===reference(dot)?current.phase:"unknown";
}
export const dotPhaseLabels:Record<DotPhase,string>={unknown:"Sem atividade observada",awaiting:"Aguardando autorização",working:"Trabalhando · envio local em andamento",completed:"Concluído · resposta verificada",unconfirmed:"Falha ou estado não confirmado"};
