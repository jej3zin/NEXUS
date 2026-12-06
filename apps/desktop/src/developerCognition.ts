import {envelope} from "./developerMetadata";

export const proposalPaths=[
 "apps/backend/nexus/agenda_events.py","apps/backend/nexus/ollama_metrics.py",
 "apps/desktop/src/agendaCalendar.ts","apps/desktop/src/audioSpectrum.ts",
 "apps/desktop/src/chatReactions.ts","apps/desktop/src/profileSounds.ts",
 "apps/desktop/src/memoryUniverse.ts"
] as const;
export type ProposalInput={source:string;receipt:string;paths:string[];goal:string;name:string;digest:string;confirmed:boolean};
const sha=(v:unknown):v is string=>typeof v==="string"&&/^[0-9a-f]{64}$/.test(v);
export function validProposalInput(r:ProposalInput){
 return /^[A-Za-z0-9_-]{1,64}$/.test(r.source)&&sha(r.receipt)&&sha(r.digest)
 &&r.paths.length>=1&&r.paths.length<=2&&new Set(r.paths).size===r.paths.length
 &&r.paths.every(p=>proposalPaths.some(x=>x===p))&&r.goal.trim().length>0&&r.goal.length<=1000
 &&r.name.trim().length>0&&r.name.length<=200&&r.confirmed===true;
}
export function parseProposal(value:unknown,input:ProposalInput){
 const r=envelope(value);
 if(r.version!==1||r.state!=="proposal"||r.tests_executed!==false||r.source_written!==false||
 r.provider!=="ollama"||r.source!==input.source||r.source_receipt_sha256!==input.receipt||
 r.model_identity!==input.name+"@"+input.digest||r.goal!==input.goal||
 !Array.isArray(r.paths)||JSON.stringify(r.paths)!==JSON.stringify([...input.paths].sort())||
 !sha(r.model_output_sha256)||typeof r.final_lf_appended!=="boolean"||
 (r.output_format!=="git-diff-v1"&&r.output_format!=="exact-replacement-v1")||
 (r.output_format==="git-diff-v1"&&(r.final_lf_appended===(r.model_output_sha256===r.patch_sha256)))||
 (r.output_format==="exact-replacement-v1"&&(r.final_lf_appended||r.model_output_sha256===r.patch_sha256))||
 !sha(r.patch_sha256)||!sha(r.proposal_sha256)||!sha(r.prompt_sha256)||!sha(r.model_profile_sha256)||
 typeof r.model_revision!=="number"||!Number.isSafeInteger(r.model_revision)||r.model_revision<1||
 typeof r.patch!=="string"||new TextEncoder().encode(r.patch).length>16384||!r.patch.startsWith("diff --git ")||!r.patch.endsWith("\n")||
 !Array.isArray(r.changes)||r.changes.length<1||r.changes.length>input.paths.length)throw Error("Invalid proposal evidence");
 const paths=new Set<string>();
 for(const entry of r.changes){
  if(!entry||typeof entry!=="object"||typeof entry.path!=="string"||!input.paths.includes(entry.path)||
   paths.has(entry.path)||!sha(entry.before_sha256)||!sha(entry.after_sha256)||entry.before_sha256===entry.after_sha256)throw Error("Invalid change evidence");
  paths.add(entry.path);
 }
 return {output_format:r.output_format,model_output_sha256:r.model_output_sha256,final_lf_appended:r.final_lf_appended,patch:r.patch,patch_sha256:r.patch_sha256,proposal_sha256:r.proposal_sha256,model_identity:r.model_identity as string,paths:[...paths]};
}
