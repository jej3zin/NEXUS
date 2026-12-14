import {describe,it,expect} from "vitest";
import {parseStartup,startupNotice} from "./developerStartup";
const session="a".repeat(32),release_sha="b".repeat(40);
const checks={release_tree:"passed",backend:"passed",desktop:"passed",database:"passed"};
const result={session,release_sha,state:"passed",timestamp:"2026-12-06T00:00:00Z",checks};
const report={session,release_sha,state:"passed",result,authorization_to_execute:false};
describe("startup evidence",()=>{
 it("parses complete evidence and maps a stable notification",()=>{
  const parsed=parseStartup(report);
  expect(parsed.state).toBe("passed");
  expect(startupNotice(parsed)).toBeNull();
 });
 it("never announces pending or disabled as success",()=>{
  expect(startupNotice(parseStartup({...report,state:"pending",result:null}))).toBeNull();
  expect(startupNotice(parseStartup({session:null,release_sha:null,state:"disabled",result:null,authorization_to_execute:false}))).toBeNull();
 });
 it("rejects missing or inconsistent successful evidence",()=>{
  expect(()=>parseStartup({...report,result:null})).toThrow();
  expect(()=>parseStartup({...report,result:{...result,checks:{...checks,database:"failed"}}})).toThrow();
  expect(()=>parseStartup({...report,result:{...result,session:"c".repeat(32)}})).toThrow();
  expect(()=>parseStartup({...report,authorization_to_execute:true})).toThrow();
 });
 it("warns on cancelled and incomplete evidence",()=>{
  expect(startupNotice(parseStartup({...report,state:"cancelled",result:null}))?.category).toBe("warning");
  expect(startupNotice(parseStartup({...report,state:"incomplete",result:null}))?.category).toBe("warning");
 });
 it("notifies actionable integrity failures",()=>{
  const failure=parseStartup({
   ...report,state:"failed",
   result:{
    ...result,state:"failed",
    checks:{...checks,database:"failed"}
   }
  });
  expect(startupNotice(failure)?.category).toBe("error");
  expect(startupNotice(failure)?.source).toBe("developer-startup:"+session);
 });

});
