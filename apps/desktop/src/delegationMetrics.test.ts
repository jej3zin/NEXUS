import {expect,test} from "vitest";
import type {Report} from "./delegations";
import {median,summarize} from "./delegationMetrics";

const time=(ms:number)=>new Date(ms).toISOString();
function formal(state:string, actions:string[], attempts=1):Report["formal"][number] {
  return {agent:"reviewer",task_key:"review",state,attempts,receipt_sha256:null,claims_match_attempts:true,
    events:actions.map((action,id)=>({action,id,timestamp:time(id*100)}))};
}
function dot(states:string[],execution_id="one"):Report["advisory"][number] {
  return {agent:"reviewer",task_key:"review",state:states.at(-1)!,execution_id,agent_revision:0,model_revision:1,
    checkpoint:"a".repeat(64),checkpoint_matches:true,trace_complete:true,receipt_sha256:null,
    events:states.map((state,id)=>({state,id,timestamp:time(20*id)}))};
}
function report(tasks:Report["formal"]=[],dots:Report["advisory"]=[]):Report {
  return {project_id:"project",checkpoint:"a".repeat(64),authorization_to_execute:false,
    formal:tasks,advisory:dots,invalid_bindings:0,window_limited:false};
}

test("median does not invent observations or mutate inputs",()=>{
  const values=[30,1,0,9];
  expect(median([])).toBeNull();
  expect(median([0])).toBe(0);
  expect(median([90,5,25])).toBe(25);
  expect(median(values)).toBe(5);
  expect(values).toEqual([30,1,0,9]);
});
test("a retry preserves a historic failure and measures only the successful attempt",()=>{
  const t=formal("completed",["claimed","failed","retry_authorized","claimed","agent_handoff","result_ready","accepted"],2);
  t.events[6].timestamp=time(900);
  const [g]=summarize(report([t]),1000);
  expect(g).toMatchObject({accepted:1,tasks:1,attempts:2,failures:1,interruptions:0});
  expect(g.samples.formal).toEqual([200]);
  expect(g.samples.review).toEqual([400]);
  expect(g.issues[0].reason).toContain("aceita depois");
});
test("separates queue, output, waiting for human review, and active work",()=>{
  const t=formal("awaiting_review",["claimed","result_ready"]);
  const d=dot(["queued","running","completed"]);
  d.events[2].timestamp=time(250);
  const [g]=summarize(report([t],[d,dot(["queued"],"two"),dot(["queued","running"],"three")]),1000);
  expect(g).toMatchObject({reviewing:1,accepted:0,proposals:1,dots:3,queued:1,running:1});
  expect(g.samples).toEqual({queue:[20,20],dot:[230],review:[],formal:[100]});
  expect(g.open.map(x=>[x.phase,x.elapsed])).toEqual([["queue",1000],["dot",980],["review",900]]);
});
test("keeps specialist groups independent and counts cancellations separately",()=>{
  const plan={...formal("running",["claimed"]),agent:"planner",task_key:"plan"};
  const groups=summarize(report([plan],[dot(["queued","cancelled"])]),500);
  expect(groups[0]).toMatchObject({agent:"planner",running:1,dots:0,cancelled:0});
  expect(groups[1]).toMatchObject({agent:"reviewer",cancelled:1,failures:0,tasks:0});
  expect(summarize(report(),500)).toEqual([]);
});
test("distinguishes pre-start failure, execution failure and stop",()=>{
  const [g]=summarize(report([],[
    dot(["queued","failed"]),dot(["queued","running","failed"],"two"),
    dot(["queued","running","stopping","interrupted"],"three")
  ]),500);
  expect(g).toMatchObject({failures:2,interruptions:1,proposals:0});
  expect(g.issues[0].reason).toContain("antes do início");
  expect(g.issues[1].reason).toContain("durante a execução");
  expect(g.issues[2].reason).toContain("durante a parada");
  expect(g.samples.dot).toEqual([]);
});
test("retained suffixes and clock divergence cannot create durations",()=>{
  const d=dot(["running","failed"]);
  d.trace_complete=false;
  const t=formal("completed",["claimed","result_ready","accepted"]);
  t.events[2].timestamp=time(1);
  const [g]=summarize(report([t],[d,dot(["queued","running"],"two")]),15);
  expect(g).toMatchObject({excluded:3,failures:1});
  expect(g.samples).toEqual({dot:[],formal:[],queue:[],review:[]});
  expect(g.open).toEqual([]);
  expect(g.issues.some(i=>i.reason.includes("indeterminada"))).toBe(true);
  expect(summarize(report([t]),500)[0].excluded).toBe(1);
});
test("invalid sources and absent claim evidence are visible",()=>{
  const invalid={...formal("awaiting_review",["claimed","result_ready"]),integrity:"invalid"};
  const lost={...formal("interrupted",[]),claims_match_attempts:false,task_key:"archive"};
  const [g]=summarize(report([invalid,lost]),500);
  expect(g).toMatchObject({excluded:2,interruptions:1});
  expect(g.samples.formal).toEqual([]);
  expect(g.open).toEqual([]);
});
test("interruption on pause is counted once with or without a final event",()=>{
  for(const path of [["claimed"],["claimed","interrupted"]]){
    expect(summarize(report([formal("interrupted",path)]),500)[0].interruptions).toBe(1);
  }
});
