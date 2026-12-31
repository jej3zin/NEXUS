import {expect,test} from "vitest";
import {dotAdvice,recoveryAdvice,type Snapshot} from "./recoveryAdvice";
import type {Report} from "./delegations";

const receipt="f".repeat(64);
function fixture(){
  return {
    state:"active",
    tasks:[{key:"review",state:"failed",attempts:1,definition:{kind:"agent",depends_on:[] as string[]}}],
    recovery:{state_sha256:"a".repeat(64),attempts_remaining:1,retry:{review:receipt},resume:null as string|null},
    coordination:{state_sha256:"a".repeat(64),authorization_to_execute:false as const,executor_busy:false as boolean,
      tasks:[{key:"review",decision:"review_retry",missing_dependencies:[] as string[],handoff_integrity:"none"}]}
  } satisfies Snapshot;
}
test("retry is advisory, preserves the snapshot and contains no receipt",()=>{
  for(const state of ["interrupted","failed"]){
    const p=fixture();
    p.tasks[0].state=state;
    const before=structuredClone(p);
    const advice=recoveryAdvice(p);
    expect(advice.map(a=>a.category)).toEqual(["retry"]);
    expect(JSON.stringify(advice)).not.toContain(receipt);
    expect(p).toEqual(before);
  }
});
test("refuses inconsistent and missing snapshots",()=>{
  const p=fixture();
  for(const changed of [{...p,recovery:undefined},{...p,coordination:undefined},
    {...p,coordination:{...p.coordination,state_sha256:receipt}},
    {...p,coordination:{...p.coordination,tasks:[]}},
    {...p,coordination:{...p.coordination,authorization_to_execute:true}}])
    expect(recoveryAdvice(changed)[0].category).toBe("intervention");
});
test("retry requires the server decision, receipt, dependency acceptance and budget",()=>{
  for(const change of [
    (p:ReturnType<typeof fixture>)=>p.recovery.retry.review="bad",
    (p:ReturnType<typeof fixture>)=>p.coordination.tasks[0].decision="blocked",
    (p:ReturnType<typeof fixture>)=>p.tasks[0].attempts=2,
    (p:ReturnType<typeof fixture>)=>p.recovery.attempts_remaining=0,
    (p:ReturnType<typeof fixture>)=>p.tasks[0].definition.depends_on.push("source"),
    (p:ReturnType<typeof fixture>)=>p.coordination.tasks[0].missing_dependencies.push("source"),
    (p:ReturnType<typeof fixture>)=>p.tasks[0].definition.kind="manual"
  ]){
    const p=fixture();
    change(p);
    expect(recoveryAdvice(p)[0].category).toBe("intervention");
  }
});
test("paused projects surface resume only with a receipt",()=>{
  const p=fixture();
  p.state="paused";
  expect(recoveryAdvice(p)[0].category).toBe("intervention");
  p.recovery.resume=receipt;
  expect(recoveryAdvice(p).map(a=>a.category)).toEqual(["resume"]);
  expect(JSON.stringify(recoveryAdvice(p))).not.toContain(receipt);
});
test("busy executor and terminal projects never offer another attempt",()=>{
  const p=fixture();
  p.coordination.executor_busy=true;
  expect(recoveryAdvice(p)[0].message).toContain("Aguarde");
  for (const state of ["draft","completed","superseded","cancelled"])
    expect(recoveryAdvice({...p,state})).toEqual([]);
});
test("invalid handoffs take priority even after acceptance",()=>{
  const p=fixture();
  p.tasks[0].state="completed";
  p.coordination.tasks[0].handoff_integrity="invalid";
  expect(recoveryAdvice({...p,state:"completed"})[0].category).toBe("intervention");
});
test("distinguishes manual work and delivered results from unstarted tasks",()=>{
  const p=fixture();
  p.tasks[0].state="pending";
  p.coordination.tasks[0].decision="review_execution";
  expect(recoveryAdvice(p)).toEqual([]);
  p.tasks[0].definition.kind="manual";
  p.coordination.tasks[0].decision="manual_review";
  expect(recoveryAdvice(p)[0].message).toContain("manual");
  p.tasks[0].definition.kind="skill";
  p.tasks[0].state="awaiting_review";
  p.coordination.tasks[0].decision="review_result";
  expect(recoveryAdvice(p)[0].message).toContain("critério");
});
test("Dot incidents require independent review and cannot trigger a formal retry",()=>{
  const d:Report["advisory"][number]={task_key:"review",agent:"reviewer",state:"failed",execution_id:"id",
    checkpoint:receipt,checkpoint_matches:true,trace_complete:true,events:[],agent_revision:0,model_revision:1,receipt_sha256:null};
  expect(dotAdvice(d)).toContain("consentimento");
  expect(dotAdvice({...d,trace_complete:false})).toContain("parcial");
  expect(dotAdvice({...d,checkpoint_matches:false})).toContain("mudou");
  for (const state of ["cancelled","completed","queued","running"])
    expect(dotAdvice({...d,state})).toBeNull();
});
