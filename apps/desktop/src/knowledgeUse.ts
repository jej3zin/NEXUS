import {checkEmbeddingSetting,maxRevision,type EmbeddingSetting} from "./knowledgeSettings";

export type ChatEmbeddingSelection={session:string;revision:number;label:string};
export function selectChatEmbedding(raw:unknown,session:string):ChatEmbeddingSelection {
 const setting=checkEmbeddingSetting(raw),p=setting.preference;
 if(!session||!p||setting.revision<1)throw new Error("Nenhuma preferência salva.");
 return {session,revision:setting.revision,label:p.provider+" / "+p.model+" · "+p.context_tokens+" tokens · SHA-256 "+p.digest};
}
export function chatEmbeddingRequest(selection:ChatEmbeddingSelection|null,session:string,attachmentCount:number){
 if(!selection||selection.session!==session)return null;
 if(!Number.isSafeInteger(selection.revision)||selection.revision<1||selection.revision>maxRevision||attachmentCount!==0)throw new Error("Seleção de embeddings incompatível.");
 return {revision:selection.revision,confirmed:true};
}
export function savedIndexRequest(setting:EmbeddingSetting|null,dimensions:number){
 if(!setting?.preference||!Number.isSafeInteger(setting.revision)||setting.revision<1||setting.revision>maxRevision||!Number.isSafeInteger(dimensions)||dimensions<1||dimensions>2048)throw new Error("Configuração de índice inválida.");
 return {revision:setting.revision,dimensions,scope:"chunks",confirmed:true};
}
export type IndexStatus={available:boolean;active:boolean;scope:"window"|"chunks"|null;report:null|{state:string;processed?:number;reused?:number;completed_memories?:number;skipped_memories?:number;done?:boolean;eligible?:number;indexed?:number;remaining?:number}};
const natural=(v:unknown):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=0;
export function checkIndexStatus(raw:unknown):IndexStatus {
 const p=raw as Record<string,unknown>|null;
 if(!p||typeof p.available!=="boolean"||typeof p.active!=="boolean"||p.session_only!==true||p.batch_size!==1||!(p.scope===null||p.scope==="chunks"||p.scope==="window")||(p.active&&(!p.available||p.scope===null)))throw new Error("Estado de índice inválido.");
 let report:IndexStatus["report"]=null;
 if(p.report!==null){
  const r=p.report as Record<string,unknown>|null;
  if(!r||typeof r.state!=="string"||!["waiting","waiting_for_idle","indexing","yielded_to_chat","ok","unavailable","revoked","failed","paused"].includes(r.state))throw new Error("Relatório de índice inválido.");
  report={state:r.state};
  if(r.state==="ok"){
   if(p.scope==="chunks"){
    if(r.scope!=="chunks"||!natural(r.processed)||!natural(r.reused)||!natural(r.completed_memories)||(r.skipped_memories!==undefined&&!natural(r.skipped_memories))||typeof r.done!=="boolean")throw new Error("Progresso inválido.");
    report={state:r.state,processed:r.processed,reused:r.reused,completed_memories:r.completed_memories,skipped_memories:natural(r.skipped_memories)?r.skipped_memories:0,done:r.done};
   }else if(p.scope==="window"){
    if(!natural(r.eligible)||!natural(r.indexed)||!natural(r.processed)||!natural(r.remaining))throw new Error("Progresso inválido.");
    report={state:r.state,eligible:r.eligible,indexed:r.indexed,processed:r.processed,remaining:r.remaining};
   }else throw new Error("Escopo inválido.");
  }
 }
 return {available:p.available,active:p.active,scope:p.scope,report};
}
