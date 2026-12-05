import {describe,it,expect} from "vitest";
import {mergeOperationalNotices} from "./operationalNotices";
import {type Notice} from "./notifications";
const signal="disk_low";
const active={state:"needs_review",active:[signal],cleared:[]};
const cleared={state:"observing",active:[],cleared:[signal]};
describe("operational notices",()=>{
 it("creates one local critical incident and deduplicates repeated observations",()=>{
  const first=mergeOperationalNotices([],active,100);
  expect(first).toHaveLength(1);
  expect(first[0]).toMatchObject({source:"operational:disk_low",critical:true,category:"warning"});
  expect(mergeOperationalNotices(first,active,200)).toBe(first);
  const dismissed=first.map(x=>({...x,dismissed:true}));
  expect(mergeOperationalNotices(dismissed,active,300)).toBe(dismissed);
 });
 it("does not resolve incidents when observation is stale, private, absent or unknown",()=>{
  const list=mergeOperationalNotices([],active,100);
  for(const state of ["stale","disabled","paused","warming_up","unavailable"])
   expect(mergeOperationalNotices(list,{state,active:[],cleared:[signal]},200)).toBe(list);
  expect(mergeOperationalNotices(list,{state:"observing",active:[],cleared:[]},200)).toBe(list);
 });
 it("resolves only an explicit cleared signal and allows a later recurrence",()=>{
  const first=mergeOperationalNotices([],active,100);
  const normal=mergeOperationalNotices(first,cleared,200);
  expect(normal[0].resolved).toBeTruthy();
  const recurrence=mergeOperationalNotices(normal,active,100);
  expect(recurrence).toHaveLength(2);
  expect(recurrence[0].id).not.toBe(first[0].id);
 });
 it("rejects malformed, contradictory and investigation-only signals",()=>{
  for(const raw of [null,{}, {...active,active:["backend_rss_growth"]},
   {...active,cleared:[signal]}, {...active,active:[signal,signal]}])
   expect(mergeOperationalNotices([],raw,100)).toEqual([]);
 });
 it("bounds only resolved operational notices",()=>{
  const other:Notice={id:"other",category:"info",title:"Outro",message:"Evento",at:1};
  let rows=[other];
  for(let i=0;i<40;i++){
   rows=mergeOperationalNotices(rows,active,i*2);
   rows=mergeOperationalNotices(rows,cleared,i*2+1);
  }
  expect(rows).toHaveLength(33);
  expect(rows).toContain(other);
 });
});
