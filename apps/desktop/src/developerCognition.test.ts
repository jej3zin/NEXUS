import {describe,it,expect} from "vitest";
import {parseProposal,proposalPaths,validProposalInput,type ProposalInput} from "./developerCognition";
const p=proposalPaths[0],hash="a".repeat(64);
const input:ProposalInput={source:"fixture",receipt:hash,paths:[p],goal:"Correct fixture",name:"qwen3:4b",digest:hash,confirmed:true};
const result={version:1,state:"proposal",tests_executed:false,source_written:false,authorization_to_execute:false,
 provider:"ollama",source:input.source,source_receipt_sha256:hash,model_identity:input.name+"@"+hash,
 goal:input.goal,paths:[p],patch_sha256:hash,proposal_sha256:hash,prompt_sha256:hash,model_profile_sha256:hash,
 model_revision:1,patch:"diff --git a/"+p+" b/"+p+"\n",
 changes:[{path:p,before_sha256:hash,after_sha256:"b".repeat(64)}]};
describe("Developer cognition",()=>{
 it("requires an explicit valid scope",()=>{
  expect(validProposalInput(input)).toBe(true);
  expect(validProposalInput({...input,confirmed:false})).toBe(false);
  expect(validProposalInput({...input,paths:["apps/backend/nexus/guardian.py"]})).toBe(false);
  expect(validProposalInput({...input,paths:[p,p]})).toBe(false);
 });
 it("parses a bounded inert proposal",()=>{
  expect(parseProposal(result,input).patch_sha256).toBe(hash);
 });
 it("rejects authority and mismatched source or model",()=>{
  for(const bad of [{authorization_to_execute:true},{source_written:true},{tests_executed:true},
   {source:"other"},{model_identity:"other"},{paths:[proposalPaths[1]]}])
   expect(()=>parseProposal({...result,...bad},input)).toThrow();
 });
 it("rejects invalid change scope or digest",()=>{
  expect(()=>parseProposal({...result,patch_sha256:"invalid"},input)).toThrow();
  expect(()=>parseProposal({...result,changes:[{...result.changes[0],path:"other"}]},input)).toThrow();
 });
});
