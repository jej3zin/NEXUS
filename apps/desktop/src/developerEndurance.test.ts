import {describe,it,expect} from "vitest";
import {normalizeRunId,parseEnduranceRecord,parseEndurancePage,reviewRecords,parseReservationObservation} from "./developerEndurance";

const run="d".repeat(32),id="dddddddd-dddd-dddd-dddd-dddddddddddd",sha="a".repeat(40);
const row={run_id:run,release_sha:sha,mode:"pilot",state:"outcome_unrecorded",
 evidence:null,evidence_sha256:null,authorization_to_execute:false,integration_allowed:false,live_status_verified:false};
const evidence={protocol:"g6-v1",run_id:run,release_sha:sha,mode:"pilot",
 scope:"g6-v1:"+"b".repeat(64),state:"observations_validated",integration_allowed:false,
 elapsed_ms:192648,rounds:3,samples:43,exact_matches:9};
const complete={...row,state:"completed",evidence,evidence_sha256:"c".repeat(64)};
describe("G6 historical evidence",()=>{
 it("normalizes only a UUID or exact compact identity",()=>{
  expect(normalizeRunId(run)).toBe(id);expect(normalizeRunId(id.toUpperCase())).toBe(id);
  for(const v of ["../guardian","",run+"a",id+"?start"])expect(normalizeRunId(v)).toBeNull();
 });
 it("keeps intent distinct from live execution",()=>{
  expect(parseEnduranceRecord(row,id).state).toBe("outcome_unrecorded");
  expect(parseEnduranceRecord({...row,state:"interrupted"},id).evidence).toBeNull();
 });
 it("rejects authority, mismatch and invented live status",()=>{
  for(const change of [{authorization_to_execute:true},{integration_allowed:true},{live_status_verified:true},
   {run_id:"e".repeat(32)},{release_sha:"bad"},{state:"running"},{mode:"other"}])
   expect(()=>parseEnduranceRecord({...row,...change},id)).toThrow();
 });
 it("requires consistent completion evidence",()=>{
  expect(parseEnduranceRecord(complete,id).evidence?.rounds).toBe(3);
  for(const change of [{rounds:2},{samples:2},{exact_matches:8},{elapsed_ms:NaN},
   {elapsed_ms:900001},{release_sha:"b".repeat(40)},{integration_allowed:true},{run_id:"e".repeat(32)}])
   expect(()=>parseEnduranceRecord({...complete,evidence:{...evidence,...change}},id)).toThrow();
  expect(()=>parseEnduranceRecord({...complete,evidence:null},id)).toThrow();
  expect(()=>parseEnduranceRecord({...complete,state:"interrupted"},id)).toThrow();
 });
 it("checks the minimum duration for prolonged modes",()=>{
  for(const [mode,elapsed,rounds] of [["8h",28800000,120],["72h",259200000,1080]] as const){
   const e={...evidence,mode,elapsed_ms:elapsed,rounds,samples:rounds,exact_matches:rounds*3};
   expect(parseEnduranceRecord({...complete,mode,evidence:e},id).evidence?.elapsed_ms).toBe(elapsed);
   expect(()=>parseEnduranceRecord({...complete,mode,evidence:{...e,elapsed_ms:elapsed-1}},id)).toThrow();
  }
 });
});


describe("Recent G6 history",()=>{
 const list={items:[row],has_more:false,authorization_to_execute:false,integration_allowed:false,live_status_verified:false};
 it("distinguishes empty records from failure",()=>{
  expect(parseEndurancePage({...list,items:[]}).items).toEqual([]);
  expect(parseEndurancePage(list).items[0].state).toBe("outcome_unrecorded");
  for(const value of [{...list,items:[row,row]},{...list,items:Array(21).fill(row)},
   {...list,has_more:true},{...list,live_status_verified:true},{...list,integration_allowed:true},
   {...list,authorization_to_execute:true}])expect(()=>parseEndurancePage(value)).toThrow();
 });
 it("flags only historical failures and interruptions for review",()=>{
  for(const state of ["failed","interrupted","cancelled","outcome_unrecorded"]){
   const page=parseEndurancePage({...list,items:[{...row,state}]});
   expect(reviewRecords(page).length).toBe(["failed","interrupted"].includes(state)?1:0);
  }
  expect(reviewRecords(parseEndurancePage({...list,items:[complete]}))).toEqual([]);
 });
});


describe("G6 reservation observations",()=>{
 const observation={state:"no_marker_observed",run_id:null,authorization_to_execute:false,
  integration_allowed:false,live_status_verified:false,intervention_required:null};
 it("distinguishes busy, no marker and pending recovery",()=>{
  expect(parseReservationObservation(observation)).toEqual({state:"no_marker_observed",run_id:null});
  expect(parseReservationObservation({...observation,state:"lease_busy"}).state).toBe("lease_busy");
  expect(parseReservationObservation({...observation,state:"recovery_pending",run_id:run}))
   .toEqual({state:"recovery_pending",run_id:run});
 });
 it("rejects invented authority, identity and intervention claims",()=>{
  for(const change of [{state:"running"},{state:"recovery_pending"},{run_id:run},
    {authorization_to_execute:true},{integration_allowed:true},{live_status_verified:true},
    {intervention_required:true},{intervention_required:false}])
   expect(()=>parseReservationObservation({...observation,...change})).toThrow();
 });
});
