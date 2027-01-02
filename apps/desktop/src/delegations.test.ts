import {expect, test} from "vitest";
import {readDelegations, StaleSelection, type Report, type Scope} from "./delegations";

const project="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa";
const execution="bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb";
const checkpoint="a".repeat(64);
const scope={kind:"project",project,checkpoint} as const;
const dotScope={kind:"dot",project,task:"review",agent:"reviewer",execution,state:"completed",checkpoint} as const;
function sample(): Report {
  const task={task_key:"review",agent:"reviewer"};
  return {project_id:project,checkpoint,authorization_to_execute:false,invalid_bindings:0,window_limited:false,
    formal:[{...task,state:"pending",attempts:0,claims_match_attempts:true,events:[],receipt_sha256:null}],
    advisory:[{...task,state:"completed",execution_id:execution,checkpoint,checkpoint_matches:true,
      trace_complete:true,agent_revision:0,model_revision:1,receipt_sha256:"c".repeat(64),
      events:["queued","running","completed"].map((state,id)=>({id,state,timestamp:"2026-12-31T03:04:05.123+00:00"}))}]};
}
test("keeps completed proposals separate from pending work",()=>{
  const r=readDelegations(sample(),scope);
  expect(r.formal[0].receipt_sha256).toBeNull();
  expect(r.advisory[0].receipt_sha256).toHaveLength(64);
});
test("rejects another project, stale state or an execution grant",()=>{
  expect(()=>readDelegations(sample(),{...scope,project:execution})).toThrow();
  expect(()=>readDelegations(sample(),{...scope,checkpoint:"b".repeat(64)})).toThrow(StaleSelection);
  expect(()=>readDelegations({...sample(),authorization_to_execute:true},scope)).toThrow();
});
test("matches a historical Dot by exact execution and reference",()=>{
  const r=sample();
  r.checkpoint="f".repeat(64);
  r.advisory[0].checkpoint_matches=false;
  expect(readDelegations(r,dotScope).formal).toEqual([]);
  for(const change of [{execution:project},{checkpoint:r.checkpoint},{task:"plan"},{agent:"planner"},{state:"failed"}])
    expect(()=>readDelegations(r,{...dotScope,...change})).toThrow(StaleSelection);
});
test("omits unrelated proposals from a specialist transfer",()=>{
  const r=sample();
  const t=r.formal[0];
  Object.assign(t,{state:"awaiting_review",integrity:"digest_match",sources:["plan"],receipt_sha256:checkpoint});
  const selection: Scope={kind:"formal",project,task:"review",agent:"reviewer",state:t.state};
  expect(readDelegations(r,selection).advisory).toEqual([]);
  expect(readDelegations(r,selection).formal).toEqual([t]);
});
test("rejects inconsistent or duplicated receipts",()=>{
  for(const change of [{trace_complete:false},{state:"failed"},{events:[]},{receipt_sha256:"bad"},{checkpoint_matches:false}]){
    const r=sample();
    Object.assign(r.advisory[0],change);
    expect(()=>readDelegations(r,scope)).toThrow();
  }
  const r=sample();
  r.advisory.push(r.advisory[0]);
  expect(()=>readDelegations(r,scope)).toThrow();
});
test("surfaces incomplete retention without manufacturing a receipt",()=>{
  const r=sample();
  r.window_limited=true;
  r.invalid_bindings=2;
  Object.assign(r.advisory[0],{events:[],trace_complete:false,receipt_sha256:null});
  expect(readDelegations(r,scope)).toEqual(r);
});

test("project budget counts admissions outside the displayed window",()=>{
  const r = {...sample(),window_limited:true,advisory_budget:{limit:3,used:4,remaining:0}};
  expect(readDelegations(r,scope).advisory_budget?.remaining).toBe(0);
  expect(readDelegations({...r,advisory_budget:null},scope).advisory_budget).toBeNull();
  for (const bad of [{remaining:1},{used:0,remaining:3},{used:4.2},{limit:0},{limit:61,remaining:57}]) {
    expect(()=>readDelegations({...r,advisory_budget:{...r.advisory_budget,...bad}},scope)).toThrow();
  }
});

test("usage travels with the selected execution and cannot replace a receipt",()=>{
  const r=sample();
  const usage={calls:1,wall_us:50,input_samples:1,input_tokens:4,output_samples:1,output_tokens:2,output_us:50};
  r.advisory[0].usage=usage;
  expect(readDelegations(r,dotScope).advisory[0].usage).toEqual(usage);
  r.advisory[0].receipt_sha256=null;
  expect(()=>readDelegations(r,dotScope)).toThrow();
});

test("checks committed amounts, holds and the 80 percent threshold",()=>{
  const tokens={limit:10000,used:8000,remaining:2000,warning:true};
  const dot_budget={tokens,held:0,partial:1,required_tokens:{reviewer:4608}};
  const r={...sample(),advisory_budget:{limit:2,used:1,remaining:1},dot_budget};
  expect(readDelegations(r,scope).dot_budget).toEqual(dot_budget);
  expect(readDelegations({...r,dot_budget:null},scope).dot_budget).toBeNull();
  for(const bad of [{held:1},{required_tokens:{}},{required_tokens:{reviewer:543}},{tokens:null},{tokens:{...tokens,warning:false}},
    {tokens:{...tokens,remaining:1}},{tokens:{...tokens,used:7999,remaining:2001}},{wall_us:tokens}]){
    expect(()=>readDelegations({...r,dot_budget:{...dot_budget,...bad}},scope)).toThrow();
  }
});

test("only unmeasured terminal Dots can carry a release",()=>{
  const r=sample();
  const release={reason:"interrupted",at:"2026-12-31T03:04:05.123+00:00",wall_us:1000000,tokens:4608} as const;
  const dot=r.advisory[0];
  Object.assign(dot,{state:"interrupted",receipt_sha256:null,reservation_release:release});
  dot.events[2].state="interrupted";
  r.advisory_budget={limit:2,used:1,remaining:1};
  r.dot_budget={held:0,partial:0,released:1,wall_us:{limit:1000000,used:0,remaining:1000000,warning:false}};
  expect(readDelegations(r,scope).advisory[0].reservation_release).toEqual(release);
  for(const change of [{reason:"failed"},{at:"invalid"},{wall_us:0},{tokens:4609}]){
    expect(()=>readDelegations({...r,advisory:[{...dot,reservation_release:{...release,...change}}]},scope)).toThrow();
  }
  for(const change of [{released:0},{released:2},{held:1},{released:null}]){
    expect(()=>readDelegations({...r,dot_budget:{...r.dot_budget,...change}},scope)).toThrow();
  }
  dot.usage={calls:1};
  expect(()=>readDelegations(r,scope)).toThrow();
});

test("preserves a hold with unknown outcome and rejects contradictory counts",()=>{
  const r=sample();
  r.advisory_budget={limit:2,used:1,remaining:1};
  r.dot_budget={held:1,partial:0,released:0,wall_us:{limit:1000000,used:1000000,remaining:0,warning:true}};
  r.advisory[0].reservation_retained="unknown";
  expect(readDelegations(r,scope).advisory[0].reservation_retained).toBe("unknown");
  r.dot_budget.held=0;
  expect(()=>readDelegations(r,scope)).toThrow();
});

test("projects with identical task keys and multiple Dot attempts stay isolated",()=>{
  const r=sample();
  r.advisory.push({...r.advisory[0],execution_id:project,receipt_sha256:"e".repeat(64)});
  r.formal.push({...r.formal[0],task_key:"plan",agent:"planner"});
  r.window_limited=true;
  r.invalid_bindings=1;
  r.advisory_budget={used:3,remaining:3,limit:6};
  r.dot_budget={held:0,partial:0,wall_us:{limit:8000000,used:3000000,remaining:5000000,warning:false}};
  const formal=readDelegations(r,{kind:"formal",project,task:"plan",agent:"planner",state:"pending"});
  const first=readDelegations(r,dotScope);
  const second=readDelegations(r,{...dotScope,execution:project});
  expect(first.advisory).toEqual([r.advisory[0]]);
  expect(second.advisory).toEqual([r.advisory[1]]);
  expect(formal.formal).toEqual([r.formal[1]]);
  expect(formal.advisory).toEqual([]);
  for (const view of [first,second,formal]) {
    expect(Object.keys(view).sort()).toEqual(["advisory","authorization_to_execute","checkpoint","formal","project_id"]);
    expect(view.authorization_to_execute).toBe(false);
  }
  expect(()=>readDelegations({...r,project_id:execution},dotScope)).toThrow();
  expect(readDelegations(r,scope)).toEqual(r);
});

test("a disputed measurement stays hidden in a Dot without removing the verified receipt",()=>{
  const r=sample();
  r.specialist_audit={issue:"usage",groups:[]};
  r.advisory[0].usage={calls:1,wall_us:100};
  const dot=readDelegations(r,dotScope);
  expect(dot.specialist_audit).toEqual({issue:"usage",groups:[]});
  expect(dot.advisory[0].usage).toBeUndefined();
  expect(dot.advisory[0].receipt_sha256).toBe("c".repeat(64));
  expect(r.advisory[0].usage).toBeDefined();
});

test("a formal row cannot carry the Dot discriminator or omit project diagnostics on input",()=>{
  const r=sample();
  const transfer:Scope={kind:"formal",project,task:"review",agent:"reviewer",state:"pending"};
  expect(()=>readDelegations({...r,formal:[{...r.formal[0],execution_id:execution}]},transfer)).toThrow();
  for(const change of [{invalid_bindings:undefined},{window_limited:undefined}])
    expect(()=>readDelegations({...r,...change},transfer)).toThrow();
});
