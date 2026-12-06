import {describe,it,expect} from "vitest";
import {parseProposal,proposalPaths,validProposalInput,type ProposalInput} from "./developerCognition";
const p=proposalPaths[0],hash="a".repeat(64);
const input:ProposalInput={source:"fixture",receipt:hash,paths:[p],goal:"Correct fixture",name:"qwen3:4b",digest:hash,confirmed:true};
const result={version:1,state:"proposal",tests_executed:false,source_written:false,authorization_to_execute:false,
 provider:"ollama",source:input.source,source_receipt_sha256:hash,model_identity:input.name+"@"+hash,
 model_output_sha256:hash,final_lf_appended:false,output_format:"git-diff-v1",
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
 it("requires consistent normalization evidence",()=>{
  expect(parseProposal({...result,model_output_sha256:"c".repeat(64),final_lf_appended:true},input).final_lf_appended).toBe(true);
  expect(()=>parseProposal({...result,final_lf_appended:true},input)).toThrow();
  expect(()=>parseProposal({...result,model_output_sha256:"c".repeat(64)},input)).toThrow();
  expect(()=>parseProposal({...result,patch:result.patch.trimEnd()},input)).toThrow();
 });
 it("distinguishes compiled replacements from direct diffs",()=>{
  const compiled={...result,output_format:"exact-replacement-v1",model_output_sha256:"c".repeat(64)};
  expect(parseProposal(compiled,input).output_format).toBe("exact-replacement-v1");
  expect(()=>parseProposal({...compiled,final_lf_appended:true},input)).toThrow();
  expect(()=>parseProposal({...compiled,model_output_sha256:hash},input)).toThrow();
  expect(()=>parseProposal({...result,output_format:"unknown"},input)).toThrow();
 });
 it("rejects invalid change scope or digest",()=>{
  expect(()=>parseProposal({...result,patch_sha256:"invalid"},input)).toThrow();
  expect(()=>parseProposal({...result,changes:[{...result.changes[0],path:"other"}]},input)).toThrow();
 });
});
