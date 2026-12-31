/** Portable Dot review and explicit dispatch contract, independent of chat layout. */
import {parseDot,type Dot} from "./unifiedCapabilities";

export type ProjectDotRef=Readonly<{project_id:string;task_key:string;checkpoint:string}>;
export type ProjectDotProposal=Readonly<{project_ref:ProjectDotRef;agent:"planner"|"archivist"|"reviewer";goal:string;authorization_to_execute:false}>;
export type DotHandoff = Readonly<{dot:Dot; goal:string;projectRef?:ProjectDotRef}>;
export function prepareDotHandoff(dot:unknown,goal:string,projectRef?:ProjectDotRef):DotHandoff {
 const reference=parseDot(dot);
 if(reference.agent==="developer"||typeof goal!=="string"||!goal.trim()||goal.length>4000)throw Error("Invalid handoff");
 if(projectRef&&(!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(projectRef.project_id)||!/^[a-z][a-z0-9-]{0,39}$/.test(projectRef.task_key)||!/^[0-9a-f]{64}$/.test(projectRef.checkpoint)||reference.provider!=="ollama"||reference.skill!==null))throw Error("Invalid project handoff");
 return Object.freeze({dot:Object.freeze(reference),goal,...(projectRef?{projectRef:Object.freeze({...projectRef})}:{})});
}
export function dotPreviewArgs(intent:DotHandoff){
 return {action:"dot-preview",agent:intent.dot.agent,provider:intent.dot.provider,goal:intent.goal,
  task:JSON.stringify({model:intent.dot.model,skill:intent.dot.skill,...(intent.projectRef?{project_ref:intent.projectRef}:{})}),confirmed:true};
}
export type DotReview=Readonly<{agent_revision:number;model_revision:number;guardian_epoch:number;goal_sha256:string;review_id:string}>;
export async function verifyDotReview(intent:DotHandoff,value:unknown):Promise<DotReview>{
 if(!value||typeof value!=="object"||Array.isArray(value))throw Error("Invalid review");
 const row=value as Record<string,unknown>,dot=intent.dot;
 const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(intent.goal))),b=>b.toString(16).padStart(2,"0")).join("");
 const integer=(v:unknown,min:number):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=min;
 if(Object.keys(row).length!==13||typeof row.review_id!=="string"||!/^[0-9a-f]{32}$/.test(row.review_id)||row.agent!==dot.agent||row.provider!==dot.provider||row.model!==dot.model||row.skill!==dot.skill||
    row.goal_sha256!==digest||!integer(row.agent_revision,0)||!integer(row.model_revision,1)||!integer(row.guardian_epoch,0)||
    row.review_only!==true||row.authorization_to_execute!==false||row.queued!==false||row.inference_executed!==false)throw Error("Unexpected review");
 return Object.freeze({agent_revision:row.agent_revision,model_revision:row.model_revision,guardian_epoch:row.guardian_epoch,goal_sha256:digest,review_id:row.review_id});
}

export function dotDispatchArgs(intent:DotHandoff,review:DotReview,mode:"task"|"always"|"persistent"|"saved"="task",permission?:DotPermission){
 if(intent.dot.provider!=="ollama"||!(/^[0-9a-f]{32}$/).test(review.review_id))throw Error("Dot runtime unavailable");
 if(mode!=="task"&&(intent.dot.skill!==null||intent.projectRef))throw Error("Standing permission is text-only");
 if(mode==="saved"&&(!permission||!matchesDotPermission(intent,review,permission)))throw Error("Permission scope changed");
 if(mode!=="saved"&&permission)throw Error("Unexpected permission");
 return {...dotPreviewArgs(intent),action:"dot-dispatch",task:JSON.stringify({model:intent.dot.model,skill:intent.dot.skill,review_id:review.review_id,
  permission_mode:mode,...(intent.projectRef?{project_ref:intent.projectRef}:{}),...(mode==="saved"?{permission_id:permission!.id}:{})})};
}
export function verifyDotResult(intent:DotHandoff,review:DotReview,value:unknown):{id:string;result:string}{
 if(!value||typeof value!=="object"||Array.isArray(value))throw Error("Invalid Dot result");
 const row=value as Record<string,unknown>,ref=row.dot as Record<string,unknown>|undefined;
 if(typeof row.id!=="string"||!(/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/).test(row.id)||
    row.agent!==intent.dot.agent||row.goal!==intent.goal||row.state!=="completed"||typeof row.result!=="string"||!row.result.trim()||row.result.length>16000||
    !ref||ref.model!==intent.dot.model||ref.skill!==intent.dot.skill||ref.provider!==intent.dot.provider||ref.goal_sha256!==review.goal_sha256)throw Error("Unbound Dot result");
 const project=ref.project_ref as Record<string,unknown>|undefined;
 if(intent.projectRef?(!project||Object.keys(project).length!==3||project.project_id!==intent.projectRef.project_id||project.task_key!==intent.projectRef.task_key||project.checkpoint!==intent.projectRef.checkpoint):project!==undefined)throw Error("Project reference changed");
 return {id:row.id,result:row.result};
}


export type DotPermission=Readonly<{id:string;agent:"planner"|"archivist"|"reviewer";provider:"ollama";model:string;skill:null;goal_sha256:string;agent_revision:number;model_revision:number;guardian_epoch:number;persistent?:true}>;
export function parseDotPermissions(value:unknown):DotPermission[]{
 if(!Array.isArray(value)||value.length>128)throw Error("Invalid permissions");
 const rows=value.map(v=>{
  if(!v||typeof v!=="object"||Array.isArray(v))throw Error("Invalid permission");
  const row=v as Record<string,unknown>;
  const integer=(v:unknown,min:number)=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=min;
  if((Object.keys(row).length!==9||"persistent" in row)&&(Object.keys(row).length!==10||row.persistent!==true))throw Error("Invalid permission kind");
  if(typeof row.id!=="string"||!/^[0-9a-f]{32}$/.test(row.id)||
     typeof row.agent!=="string"||!["planner","archivist","reviewer"].includes(row.agent)||row.provider!=="ollama"||row.skill!==null||
     typeof row.model!=="string"||!/^[A-Za-z0-9][A-Za-z0-9._:/-]{0,199}@[0-9a-f]{64}$/.test(row.model)||
     typeof row.goal_sha256!=="string"||!/^[0-9a-f]{64}$/.test(row.goal_sha256)||
     !integer(row.agent_revision,0)||!integer(row.model_revision,1)||!integer(row.guardian_epoch,0))throw Error("Invalid permission scope");
  return Object.freeze({...row}) as DotPermission;
 });
 if(new Set(rows.map(row=>row.id)).size!==rows.length)throw Error("Duplicate permission");
 return rows;
}
export function matchesDotPermission(intent:DotHandoff,review:DotReview,p:DotPermission){
 return p.agent===intent.dot.agent&&p.provider===intent.dot.provider&&p.model===intent.dot.model&&p.skill===intent.dot.skill&&
  p.goal_sha256===review.goal_sha256&&p.agent_revision===review.agent_revision&&p.model_revision===review.model_revision&&p.guardian_epoch===review.guardian_epoch;
}
export const dotPermissionsArgs={action:"dot-permissions",agent:"",goal:"",task:"",provider:"ollama"};
export function dotRevokeArgs(id:string){
 if(!/^[0-9a-f]{32}$/.test(id))throw Error("Invalid permission");
 return {...dotPermissionsArgs,action:"dot-permission-revoke",task:id,confirmed:true};
}

export const dotPermissionCapabilitiesArgs={...dotPermissionsArgs,action:"dot-permission-capabilities"};
export function canPersistDotPermission(value:unknown):boolean{
 if(!value||typeof value!=="object"||Array.isArray(value))return false;
 const row=value as Record<string,unknown>;
 return Object.keys(row).length===1&&row.persistent===true;
}
