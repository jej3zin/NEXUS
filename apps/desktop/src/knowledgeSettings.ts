import {checkHistory,validId,type History} from "./knowledgeAudit";

export type Provider="ollama"|"llamacpp"|"localai";
export type EmbeddingPreference={provider:Provider;model:string;digest:string;context_tokens:number};
export type EmbeddingSetting={revision:number;preference:EmbeddingPreference|null};
export type EmbeddingOption={identity:string;preference:EmbeddingPreference};
export const maxRevision=2147483647;
const object=(v:unknown):Record<string,unknown>=>{if(!v||typeof v!=="object"||Array.isArray(v))throw new Error("Resposta inválida.");return v as Record<string,unknown>;};
const integer=(v:unknown,min:number,max:number):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=min&&v<=max;
const provider=(v:unknown):v is Provider=>v==="ollama"||v==="llamacpp"||v==="localai";
function hash(v:unknown):string {
 if(typeof v!=="string")throw new Error("Digest inválido.");
 const d=v.startsWith("sha256:")?v.slice(7):v;
 if(d.length!==64||!/^[0-9a-f]{64}$/.test(d))throw new Error("Digest inválido.");
 return d;
}
export function normalizeEmbedding(v:unknown):EmbeddingPreference {
 const p=object(v),m=p.model;
 if(Object.keys(p).length!==4||!provider(p.provider)||typeof m!=="string"||m!==m.trim()||!/^[A-Za-z0-9][A-Za-z0-9._:/-]{0,199}$/.test(m)||m.includes("..")||m.includes("://")||/(:cloud|-cloud)$/i.test(m)||!integer(p.context_tokens,256,1048576))throw new Error("Preferência de embeddings inválida.");
 return {provider:p.provider,model:m,digest:hash(p.digest),context_tokens:p.context_tokens};
}
export function checkEmbeddingSetting(v:unknown):EmbeddingSetting {
 const p=object(v);
 if(!integer(p.revision,0,maxRevision)||(p.revision===0&&p.preference!==null))throw new Error("Revisão de configuração inválida.");
 return {revision:p.revision,preference:p.preference===null?null:normalizeEmbedding(p.preference)};
}
export function embeddingOptions(v:unknown,selected:Provider):EmbeddingOption[] {
 const p=object(v);
 if(!provider(selected)||p.provider!==selected||!Array.isArray(p.installed)||!Array.isArray(p.profiles)||p.installed.length>4096||p.profiles.length>4096)throw new Error("Catálogo local inválido.");
 const installed=new Set<string>();
 for(const item of p.installed){try{const r=object(item);const model=normalizeEmbedding({provider:selected,model:r.name,digest:r.digest,context_tokens:256});installed.add(model.model+"@"+model.digest);}catch{/* Unsupported catalog entry is not selectable. */}}
 const result=new Map<string,EmbeddingOption>();
 for(const item of p.profiles){try{const r=object(item),profile=object(r.profile);if(!Array.isArray(profile.tasks)||!profile.tasks.includes("embedding"))continue;
  const preference=normalizeEmbedding({provider:selected,model:profile.name,digest:profile.digest,context_tokens:profile.context_tokens});
  const identity=preference.model+"@"+preference.digest;
  if(r.identity===identity&&installed.has(identity))result.set(identity,{identity,preference});
 }catch{/* Invalid profile is not selectable. */}}
 return [...result.values()];
}
export function embeddingUpdate(setting:EmbeddingSetting,option:EmbeddingOption|null,context:number){
 if(!integer(setting.revision,0,maxRevision-1))throw new Error("Revisão esgotada.");
 if(option===null)return {preference:null,expected_revision:setting.revision,confirmed:true};
 const p=normalizeEmbedding(option.preference);
 if(option.identity!==p.model+"@"+p.digest||!integer(context,256,p.context_tokens))throw new Error("Contexto fora do perfil revisado.");
 return {preference:{...p,context_tokens:context},expected_revision:setting.revision,confirmed:true};
}
export function checkEmbeddingReceipt(v:unknown,request:ReturnType<typeof embeddingUpdate>):EmbeddingSetting {
 const result=checkEmbeddingSetting(v);
 if(result.revision!==request.expected_revision+1||JSON.stringify(result.preference)!==JSON.stringify(request.preference))throw new Error("Confirmação de configuração inválida.");
 return result;
}
export type LinkCandidate={history:History;reportedId:string;layer:string};
export function linkCandidate(v:unknown,id:string):LinkCandidate {
 const history=checkHistory(v,id),raw=object(object(v).record),meta=object(raw.reported_metadata);
 if(!validId(id)||typeof raw.layer!=="string"||raw.layer==="archived"||typeof meta.reported_record_id!=="string"||meta.reported_record_id.length>100||!meta.reported_record_id||!/^[A-Za-z0-9._-]+$/.test(meta.reported_record_id)||meta.source_claims_verified!==false)throw new Error("Registro estruturado ativo exigido.");
 return {history,reportedId:meta.reported_record_id,layer:raw.layer};
}
export function linkUpdate(previous:LinkCandidate,replacement:LinkCandidate,note:string){
 const a=previous.history,b=replacement.history;
 if(a.record.id===b.record.id||a.record.digest===b.record.digest||a.replacement||b.previous||b.replacement||previous.reportedId!==replacement.reportedId||previous.layer==="archived"||replacement.layer==="archived"||!note.trim()||Array.from(note).length>2000)throw new Error("Vínculo inválido ou conflitante.");
 return {previous_id:a.record.id,replacement_id:b.record.id,previous_digest:a.record.digest,replacement_digest:b.record.digest,note:note.trim(),confirmed:true};
}
export function checkLinkReceipt(v:unknown,request:ReturnType<typeof linkUpdate>){
 const p=object(v),e=object(p.link);
 if(p.retrieval_changed!==false||p.deleted!==false||p.verified!==false||e.previous_id!==request.previous_id||e.replacement_id!==request.replacement_id||e.previous_digest!==request.previous_digest||e.replacement_digest!==request.replacement_digest||e.note!==request.note||typeof e.recorded_at!=="string"||e.recorded_at.length>100)throw new Error("Confirmação de vínculo inválida.");
 return true;
}
