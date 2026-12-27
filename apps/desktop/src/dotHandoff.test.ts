import {it,expect} from "vitest";
import {prepareDotHandoff,dotPreviewArgs,verifyDotReview} from "./dotHandoff";
it("binds an immutable goal and exact Dot references; rejects changed receipts and any execution authority",async()=>{
 const dot={id:"12345678-1234-1234-1234-123456789abc",label:"Teste",agent:"reviewer",provider:"ollama",model:"local@"+"a".repeat(64),skill:"normalize@1"};
 const intent=prepareDotHandoff(dot,"abc");
 dot.model="other@"+"b".repeat(64);
 const args=dotPreviewArgs(intent);
 expect(JSON.parse(args.task)).toEqual({model:"local@"+"a".repeat(64),skill:"normalize@1"});
 expect(args.goal).toBe("abc");
 const receipt={agent:"reviewer",provider:"ollama",model:intent.dot.model,skill:intent.dot.skill,goal_sha256:"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",agent_revision:0,model_revision:1,guardian_epoch:0,review_only:true,authorization_to_execute:false,queued:false,inference_executed:false};
 expect((await verifyDotReview(intent,receipt)).model_revision).toBe(1);
 for(const bad of [{...receipt,queued:true},{...receipt,authorization_to_execute:true},{...receipt,model:dot.model},{...receipt,skill:null},{...receipt,goal_sha256:"a".repeat(64)},{...receipt,model_revision:0},{...receipt,guardian_epoch:-1},{...receipt,extra:true}])
  await expect(verifyDotReview(intent,bad)).rejects.toThrow();
 expect(()=>prepareDotHandoff(dot," ")).toThrow();
 expect(()=>prepareDotHandoff({...dot,agent:"developer"},"abc")).toThrow();
});
