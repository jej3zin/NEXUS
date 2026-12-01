import {describe,it,expect} from "vitest";
import {replaceSessionAttachments,removeSessionAttachments,maxTotalBytes,type SessionAttachments} from "./sessionAttachments";
import type {Attachment} from "./attachment";
const file=(size=1):Attachment=>({kind:"txt",file:{size} as File});
describe("session attachments",()=>{
 it("completes a request only in its original session",()=>{
  const a=file(),b=file();
  const initial=replaceSessionAttachments({},"a",[a]);
  const both=replaceSessionAttachments(initial,"b",[b]);
  const complete=replaceSessionAttachments(both,"a",old=>old.filter(x=>x!==a));
  expect(complete).toEqual({b:[b]});
  expect(both).toEqual({a:[a],b:[b]});
 });
 it("rejects oversized or excessive selections atomically",()=>{
  const state=replaceSessionAttachments({},"a",[file()]);
  expect(replaceSessionAttachments(state,"a",Array.from({length:5},()=>file()))).toBe(state);
  expect(replaceSessionAttachments(state,"a",[file(2097153)])).toBe(state);
 });
 it("limits retained attachments across conversations",()=>{
  let state:SessionAttachments={};
  for(let i=0;i<maxTotalBytes/2097152;i++)state=replaceSessionAttachments(state,String(i),[file(2097152)]);
  expect(replaceSessionAttachments(state,"extra",[file()])).toBe(state);
  state=removeSessionAttachments(state,"0");
  expect(replaceSessionAttachments(state,"extra",[file()]).extra).toHaveLength(1);
 });
});