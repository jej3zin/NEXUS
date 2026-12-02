import {describe, expect, it} from "vitest";
import {previewRecoveryImport as preview, recoveryImportPayload as payload} from "./recoveryImport";
const digest="a".repeat(64), id="aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee", session="11111111-2222-3333-4444-555555555555";
function record(){return {record_sha256:digest,draft:{proposal:{kind:"experience",content:"Recuperação observada, não comprovada.",source:`selfdev:recovery:${id}:${session}`,confidence:0.5},draft_sha256:"b".repeat(64),comparison_sha256:"c".repeat(64),review_required:true,persisted:false,improvement_verified:false,promotion_authorized:false}};}
const raw=()=>JSON.stringify(record());
describe("supervised recovery import",()=>{
 it("preserves original JSON and extracts identifiers",()=>{const text=" \n"+raw();const view=preview(text,digest);expect(payload(view,true)).toEqual({record:text,expected_record_sha256:digest,proposal_id:id,candidate_session:session,confirmed:true});});
 it("requires independent matching digest",()=>expect(()=>preview(raw(),"b".repeat(64))).toThrow());
 it("rejects invalid digest",()=>expect(()=>preview(raw(),"bad")).toThrow());
 it("requires explicit confirmation",()=>expect(()=>payload(preview(raw(),digest),false)).toThrow());
 it("rejects preview tampering",()=>expect(()=>payload({...preview(raw(),digest),content:"different"},true)).toThrow());
 it("rejects oversized UTF-8 input",()=>expect(()=>preview(raw()+"é".repeat(8192),digest)).toThrow());
 it("rejects malformed JSON",()=>expect(()=>preview("{",digest)).toThrow());
 it("rejects extra fields",()=>expect(()=>preview(JSON.stringify({...record(),command:"execute"}),digest)).toThrow());
 it("rejects unsafe content",()=>{const r=record();r.draft.proposal.content="bad\u202e";expect(()=>preview(JSON.stringify(r),digest)).toThrow();});
 it("rejects invalid identifiers",()=>{const r=record();r.draft.proposal.source="selfdev:recovery:../bad:"+session;expect(()=>preview(JSON.stringify(r),digest)).toThrow();});
 it("rejects promotion claim",()=>{const r=record();r.draft.promotion_authorized=true;expect(()=>preview(JSON.stringify(r),digest)).toThrow();});
 it("rejects claimed prior persistence",()=>{const r=record();r.draft.persisted=true;expect(()=>preview(JSON.stringify(r),digest)).toThrow();});
 it("rejects claimed verified improvement",()=>{const r=record();r.draft.improvement_verified=true;expect(()=>preview(JSON.stringify(r),digest)).toThrow();});
 it("rejects changed confidence",()=>{const r=record();r.draft.proposal.confidence=1;expect(()=>preview(JSON.stringify(r),digest)).toThrow();});
 it("keeps duplicate JSON keys for backend rejection",()=>{const text=raw().replace('"record_sha256":','"record_sha256":null,"record_sha256":');expect(payload(preview(text,digest),true).record).toBe(text);});
});
