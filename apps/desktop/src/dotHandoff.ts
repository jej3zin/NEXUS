/** Portable Dot review and explicit dispatch contract, independent of chat layout. */
import {parseDot,type Dot} from "./unifiedCapabilities";

export type DotHandoff = Readonly<{dot:Dot; goal:string}>;
export function prepareDotHandoff(dot:unknown,goal:string):DotHandoff {
 const reference=parseDot(dot);
 if(reference.agent==="developer"||typeof goal!=="string"||!goal.trim()||goal.length>4000)throw Error("Invalid handoff");
 return Object.freeze({dot:Object.freeze(reference),goal});
}
export function dotPreviewArgs(intent:DotHandoff){
 return {action:"dot-preview",agent:intent.dot.agent,provider:intent.dot.provider,goal:intent.goal,
  task:JSON.stringify({model:intent.dot.model,skill:intent.dot.skill}),confirmed:true};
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

export function dotDispatchArgs(intent:DotHandoff,review:DotReview){
 if(intent.dot.provider!=="ollama"||!(/^[0-9a-f]{32}$/).test(review.review_id))throw Error("Dot runtime unavailable");
 return {...dotPreviewArgs(intent),action:"dot-dispatch",task:JSON.stringify({model:intent.dot.model,skill:intent.dot.skill,review_id:review.review_id})};
}
export function verifyDotResult(intent:DotHandoff,review:DotReview,value:unknown):{id:string;result:string}{
 if(!value||typeof value!=="object"||Array.isArray(value))throw Error("Invalid Dot result");
 const row=value as Record<string,unknown>,ref=row.dot as Record<string,unknown>|undefined;
 if(typeof row.id!=="string"||!(/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/).test(row.id)||
    row.agent!==intent.dot.agent||row.goal!==intent.goal||row.state!=="completed"||typeof row.result!=="string"||!row.result.trim()||row.result.length>16000||
    !ref||ref.model!==intent.dot.model||ref.skill!==intent.dot.skill||ref.provider!==intent.dot.provider||ref.goal_sha256!==review.goal_sha256)throw Error("Unbound Dot result");
 return {id:row.id,result:row.result};
}
