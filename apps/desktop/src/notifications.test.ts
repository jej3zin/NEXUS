import {describe,it,expect} from "vitest";
import {countNotices,mergeNotice,noticeDurations,pending,type Notice} from "./notifications";
const n=(id:string,patch:Partial<Notice>={}):Notice=>({id,category:"info",title:"Informação",message:"Evento local",at:100,...patch});
describe("notification contract",()=>{
 it("retains the six documented category durations",()=>{
  expect(noticeDurations).toEqual({info:4000,success:3000,evolution:3000,warning:6000,error:8000,authorization:Infinity});
 });
 it("deduplicates identifiers and groups ordinary matching notices",()=>{
  const first=n("one");
  expect(mergeNotice([first],first,true)).toEqual([first]);
  expect(mergeNotice([first],n("two",{at:200}),true)).toEqual([n("two",{at:200,count:2})]);
  expect(mergeNotice([first],n("two",{at:200}),false)).toHaveLength(2);
 });
 it("never groups unresolved authorization and critical notices",()=>{
  const first=n("one",{category:"authorization"});
  expect(mergeNotice([first],n("two",{category:"authorization",at:200}),true)).toHaveLength(2);
  expect(pending(first)).toBe(true);
  expect(pending({...first,dismissed:true})).toBe(true);
  expect(pending({...first,resolved:"rejected"})).toBe(false);
  expect(pending(n("critical",{critical:true}))).toBe(true);
 });
 it("keeps read and dismissed decisions visible until they are resolved",()=>{
  const authorization = n("authorization", {category:"authorization", read:true, dismissed:true});
  const critical = n("critical", {critical:true});
  const ordinary = n("normal");
  expect(countNotices([authorization, critical, ordinary])).toEqual({attention:3, pending:2});
  expect(countNotices([
   {...authorization, resolved:"rejected"}, {...critical, read:true, resolved:"retomado"},
   {...ordinary, read:true},
  ])).toEqual({attention:0, pending:0});
 });
});
