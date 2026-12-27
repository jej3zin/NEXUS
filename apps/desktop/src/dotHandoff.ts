/** Portable review-only contract, independent of the chat and the queue. */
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
export type DotReview=Readonly<{agent_revision:number;model_revision:number;guardian_epoch:number;goal_sha256:string}>;
export async function verifyDotReview(intent:DotHandoff,value:unknown):Promise<DotReview>{
 if(!value||typeof value!=="object"||Array.isArray(value))throw Error("Invalid review");
 const row=value as Record<string,unknown>,dot=intent.dot;
 const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",new TextEncoder().encode(intent.goal))),b=>b.toString(16).padStart(2,"0")).join("");
 const integer=(v:unknown,min:number):v is number=>typeof v==="number"&&Number.isSafeInteger(v)&&v>=min;
 if(Object.keys(row).length!==12||row.agent!==dot.agent||row.provider!==dot.provider||row.model!==dot.model||row.skill!==dot.skill||
    row.goal_sha256!==digest||!integer(row.agent_revision,0)||!integer(row.model_revision,1)||!integer(row.guardian_epoch,0)||
    row.review_only!==true||row.authorization_to_execute!==false||row.queued!==false||row.inference_executed!==false)throw Error("Unexpected review");
 return Object.freeze({agent_revision:row.agent_revision,model_revision:row.model_revision,guardian_epoch:row.guardian_epoch,goal_sha256:digest});
}
