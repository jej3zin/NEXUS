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

it("requires exact text-only saved scope and refuses changed or malformed permissions",async()=>{
 const {parseDotPermissions,matchesDotPermission,dotRevokeArgs}=await import("./dotHandoff");
 const dot={id:"12345678-1234-1234-1234-123456789abc",label:"Teste",agent:"reviewer",provider:"ollama",model:"local@"+"a".repeat(64),skill:null};
 const intent=prepareDotHandoff(dot,"abc");
 const receipt={agent:"reviewer",provider:"ollama",model:dot.model,skill:null,goal_sha256:"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",review_id:"c".repeat(32),agent_revision:0,model_revision:1,guardian_epoch:0,review_only:true,authorization_to_execute:false,queued:false,inference_executed:false};
 const review=await verifyDotReview(intent,receipt);
 const raw={id:"d".repeat(32),agent:"reviewer",provider:"ollama",model:dot.model,skill:null,goal_sha256:review.goal_sha256,agent_revision:0,model_revision:1,guardian_epoch:0};
 const [permission]=parseDotPermissions([raw]);
 expect(matchesDotPermission(intent,review,permission)).toBe(true);
 expect(JSON.parse(dotDispatchArgs(intent,review,"always").task).permission_mode).toBe("always");
 expect(JSON.parse(dotDispatchArgs(intent,review,"saved",permission).task).permission_id).toBe(raw.id);
 expect(()=>dotDispatchArgs(intent,review,"saved")).toThrow();
 expect(()=>dotDispatchArgs(intent,{...review,guardian_epoch:1},"saved",permission)).toThrow();
 expect(()=>dotDispatchArgs(intent,{...review,goal_sha256:"b".repeat(64)},"saved",permission)).toThrow();
 expect(()=>dotDispatchArgs(prepareDotHandoff({...dot,skill:"normalize@1"},"abc"),review,"always")).toThrow();
 expect(()=>parseDotPermissions([raw,raw])).toThrow();
 expect(()=>parseDotPermissions([{...raw,skill:"normalize@1"}])).toThrow();
 expect(()=>parseDotPermissions([{...raw,extra:true}])).toThrow();
 expect(dotRevokeArgs(raw.id).confirmed).toBe(true);
 expect(()=>dotRevokeArgs("invalid")).toThrow();
});

it("recognizes only explicit managed persistence capability and validated persistent consent",async()=>{
 const {canPersistDotPermission,parseDotPermissions,dotPermissionCapabilitiesArgs}=await import("./dotHandoff");
 expect(canPersistDotPermission({persistent:true})).toBe(true);
 for(const v of [null, true,{persistent:false},{persistent:"true"},{persistent:true,unexpected:true}])
  expect(canPersistDotPermission(v)).toBe(false);
 expect(dotPermissionCapabilitiesArgs.action).toBe("dot-permission-capabilities");
 const dot={id:"12345678-1234-1234-1234-123456789abc",label:"Teste",agent:"reviewer",provider:"ollama",model:"local@"+"a".repeat(64),skill:null};
 const intent=prepareDotHandoff(dot,"abc");
 const receipt={agent:"reviewer",provider:"ollama",model:dot.model,skill:null,goal_sha256:"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",review_id:"c".repeat(32),agent_revision:0,model_revision:1,guardian_epoch:0,review_only:true,authorization_to_execute:false,queued:false,inference_executed:false};
 const review=await verifyDotReview(intent,receipt);
 const raw={id:"d".repeat(32),agent:"reviewer",provider:"ollama",model:dot.model,skill:null,goal_sha256:review.goal_sha256,agent_revision:0,model_revision:1,guardian_epoch:0,persistent:true};
 const [permission]=parseDotPermissions([raw]);
 expect(permission.persistent).toBe(true);
 expect(JSON.parse(dotDispatchArgs(intent,review,"persistent").task).permission_mode).toBe("persistent");
 expect(JSON.parse(dotDispatchArgs(intent,review,"saved",permission).task).permission_id).toBe(raw.id);
 expect(()=>parseDotPermissions([{...raw,persistent:false}])).toThrow();
 expect(()=>parseDotPermissions([{...raw,extra:true}])).toThrow();
 expect(()=>dotDispatchArgs(prepareDotHandoff({...dot,skill:"normalize@1"},"abc"),review,"persistent")).toThrow();
});

it("carries exact project reference in one-task review and result",async()=>{
 const dot={id:"12345678-1234-1234-1234-123456789abc",label:"Teste",agent:"reviewer",provider:"ollama",model:"local@"+"a".repeat(64),skill:null};
 const ref={project_id:"12345678-1234-1234-1234-123456789abc",task_key:"review",checkpoint:"d".repeat(64)};
 const intent=prepareDotHandoff(dot,"abc",ref);
 const receipt={agent:"reviewer",provider:"ollama",model:dot.model,skill:null,goal_sha256:"ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad",review_id:"c".repeat(32),agent_revision:0,model_revision:1,guardian_epoch:0,review_only:true,authorization_to_execute:false,queued:false,inference_executed:false};
 const review=await verifyDotReview(intent,receipt);
 expect(JSON.parse(dotPreviewArgs(intent).task).project_ref).toEqual(ref);
 expect(JSON.parse(dotDispatchArgs(intent,review).task).project_ref).toEqual(ref);
 expect(()=>dotDispatchArgs(intent,review,"always")).toThrow();
 expect(()=>dotDispatchArgs(intent,review,"persistent")).toThrow();
 expect(()=>prepareDotHandoff({...dot,skill:"normalize@1"},"abc",ref)).toThrow();
 const done={id:"12345678-1234-1234-1234-123456789abc",agent:"reviewer",goal:"abc",state:"completed",result:"Proposal",dot:{provider:"ollama",model:dot.model,skill:null,goal_sha256:review.goal_sha256,project_ref:ref}};
 expect(verifyDotResult(intent,review,done).result).toBe("Proposal");
 expect(()=>verifyDotResult(intent,review,{...done,dot:{...done.dot,project_ref:{...ref,task_key:"other"}}})).toThrow();
 expect(()=>verifyDotResult(prepareDotHandoff(dot,"abc"),review,done)).toThrow();
});
