import {it,expect} from "vitest";
import {prepareDotHandoff,dotPreviewArgs,verifyDotReview,dotDispatchArgs,verifyDotResult} from "./dotHandoff";
it("binds an immutable goal and exact Dot references; rejects changed receipts and any execution authority",async()=>{
 const dot={id:"12345678-1234-1234-1234-123456789abc",label:"Teste",agent:"reviewer",provider:"ollama",model:"local@"+"a".repeat(64),skill:"normalize@1"};
 const intent=prepareDotHandoff(dot,"abc");
 dot.model="other@"+"b".repeat(64);
 const args=dotPreviewArgs(intent);
 expect(JSON.parse(args.task)).toEqual({model:"local@"+"a".repeat(64),skill:"normalize@1"});
 expect(args.goal).toBe("abc");
 const receipt={agent:"reviewer",provider:"ollama",model:intent.dot.model,skill:intent.dot.skill,goal_sha256:"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",review_id:"c".repeat(32),agent_revision:0,model_revision:1,guardian_epoch:0,review_only:true,authorization_to_execute:false,queued:false,inference_executed:false};
 const review=await verifyDotReview(intent,receipt);
 expect(review.model_revision).toBe(1);
 expect(dotDispatchArgs(intent,review).action).toBe("dot-dispatch");
 expect(JSON.parse(dotDispatchArgs(intent,review).task).review_id).toBe(receipt.review_id);
 const done={id:"12345678-1234-1234-1234-123456789abc",agent:"reviewer",goal:"abc",state:"completed",result:"Resposta",dot:{provider:"ollama",model:intent.dot.model,skill:intent.dot.skill,goal_sha256:receipt.goal_sha256}};
 expect(verifyDotResult(intent,review,done).result).toBe("Resposta");
 expect(()=>verifyDotResult(intent,review,{...done,goal:"different"})).toThrow();
 expect(()=>verifyDotResult(intent,review,{...done,dot:{...done.dot,model:dot.model}})).toThrow();
 expect(()=>dotDispatchArgs(prepareDotHandoff({...dot,provider:"localai"},"abc"),review)).toThrow();
 for(const bad of [{...receipt,queued:true},{...receipt,authorization_to_execute:true},{...receipt,model:dot.model},{...receipt,skill:null},{...receipt,goal_sha256:"a".repeat(64)},{...receipt,model_revision:0},{...receipt,guardian_epoch:-1},{...receipt,review_id:"invalid"},{...receipt,extra:true}])
  await expect(verifyDotReview(intent,bad)).rejects.toThrow();
 expect(()=>prepareDotHandoff(dot," ")).toThrow();
 expect(()=>prepareDotHandoff({...dot,agent:"developer"},"abc")).toThrow();
});
