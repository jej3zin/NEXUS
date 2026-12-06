import {describe,it,expect} from "vitest";
import {allowedChanges,envelope,parseDetail,parseHistory,parsePage,parseRecord,parseRun} from "./developerMetadata";
const id="12345678-1234-1234-1234-123456789abc";
const record={id,kind:"review",state:"open",title:"Revisão",body:"",created_at:"2026-12-06",workspace:null,base_sha:null,head_sha:null};
const run={id,workspace:"fixture",commit_sha:"a".repeat(40),manifest:"{}",state:"passed",started_at:"2026-12-06",duration_ms:0,exit_code:0,log_sha256:null};
const page={items:[record],limit:20,offset:0,has_more:false,authorization_to_execute:false};
describe("Developer metadata boundary",()=>{
 it("requires explicit false authority",()=>{for(const value of [null,{},[],{authorization_to_execute:true},{authorization_to_execute:0}])expect(()=>envelope(value)).toThrow();expect(envelope(page)).toEqual(page);});
 it("checks page shape and request binding",()=>{expect(parsePage(page,0,parseRecord).items).toEqual([record]);for(const value of [{...page,offset:20},{...page,limit:30},{...page,items:Array(21).fill(record)},{...page,has_more:1}])expect(()=>parsePage(value,0,parseRecord)).toThrow();});
 it("rejects malformed record identities and states",()=>{for(const value of [{...record,id:"../guardian"},{...record,kind:"execute"},{...record,state:"unknown"},{...record,body:4},{...record,workspace:undefined}])expect(()=>parseRecord(value)).toThrow();});
 it("exposes only restricted transitions",()=>{expect(allowedChanges({kind:"review",state:"open"})).toEqual(["comment","request_changes"]);expect(allowedChanges({kind:"issue",state:"open"})).toEqual(["comment"]);expect(allowedChanges({kind:"release",state:"draft"})).toEqual(["comment","open"]);expect(allowedChanges({kind:"review",state:"changes_requested"})).toEqual(["comment","reopen"]);expect(allowedChanges({kind:"review",state:"approved"})).toEqual(["comment"]);});
 it("checks history and run shapes",()=>{expect(parseHistory({id,record_id:id,event:"{}",created_at:"2026-12-06"}).record_id).toBe(id);expect(()=>parseHistory({id,record_id:"bad",event:"{}",created_at:""})).toThrow();expect(parseRun(run).exit_code).toBe(0);expect(()=>parseRun({...run,exit_code:"0"})).toThrow();});
 it("rejects inconsistent or mismatched log evidence",()=>{const detail={...run,log:null,log_integrity_verified:false,authorization_to_execute:false};expect(parseDetail(detail,id).log).toBeNull();expect(()=>parseDetail(detail,"other")).toThrow();expect(()=>parseDetail({...detail,log:"test"},id)).toThrow();expect(()=>parseDetail({...detail,log_integrity_verified:true},id)).toThrow();expect(parseDetail({...detail,log:"test",log_sha256:"a".repeat(64),log_integrity_verified:true},id).log).toBe("test");});
});
