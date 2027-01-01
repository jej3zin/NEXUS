import {afterEach,beforeEach,expect,test,vi} from "vitest";
import {createAuditSchedule} from "./auditSchedule";
import {AuditExpired,EvidenceChanged,watchAudit} from "./auditFreshness";
import type {Report,Scope} from "./delegations";

const project="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa";
const other="bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb";
const task="review",agent="reviewer",state="completed",checkpoint="c".repeat(64);
const execution="dddddddd-dddd-dddd-dddd-dddddddddddd";
const formal:Scope={kind:"formal",project,agent,state,task};
const dot:Scope={kind:"dot",project,agent,state,task,execution,checkpoint};

function sample(project_id:string):Report {
  return {project_id,checkpoint,authorization_to_execute:false,invalid_bindings:0,window_limited:false,
    formal:[{task_key:task,agent,state,integrity:"no_handoff",attempts:1,claims_match_attempts:true,
      events:[],receipt_sha256:"e".repeat(64)}],
    advisory:[{task_key:task,agent,state,execution_id:execution,checkpoint,checkpoint_matches:true,
      trace_complete:true,agent_revision:0,model_revision:1,receipt_sha256:"f".repeat(64),
      events:["queued","running","completed"].map((state,id)=>({id,state,timestamp:"2026-12-31T03:04:05.123+00:00"}))}]};
}

function setup() {
  const read=vi.fn(async (id:string)=>sample(id));
  const schedule=createAuditSchedule(read);
  function open(scope:Scope) {
    const show=vi.fn(),hide=vi.fn();
    return {show,hide,close:watchAudit(scope,schedule,show,hide)};
  }
  return {read,open};
}

beforeEach(()=>{vi.useFakeTimers();});
afterEach(()=>{vi.clearAllTimers();vi.useRealTimers();});
const advance=(ms:number)=>vi.advanceTimersByTimeAsync(ms);

test.each([project,other])("one simulated hour with staggered panels for %s",async id=>{
  const {read,open}=setup();
  const a=open(formal);
  await advance(3000);
  const b=open({...dot,project:id});
  expect(read).toHaveBeenCalledTimes(2);
  await advance(3600000);
  expect(read).toHaveBeenCalledTimes(id===project?452:902);
  for(const view of [a,b]){
    expect(view.show).toHaveBeenCalledTimes(451);
    expect(view.hide).not.toHaveBeenCalled();
    view.close();
  }
  expect(a.show.mock.lastCall![0].advisory).toEqual([]);
  expect(b.show.mock.lastCall![0].formal).toEqual([]);
  expect(vi.getTimerCount()).toBe(0);
});

test("closing the earliest panel leaves the remaining timer on its original deadline",async()=>{
  const {read,open}=setup();
  const a=open(formal);
  await advance(3000);
  const b=open(dot);
  a.close();
  await advance(7999);
  expect(read).toHaveBeenCalledTimes(2);
  await advance(1);
  expect(b.show).toHaveBeenCalledTimes(2);
  expect(a.show).toHaveBeenCalledTimes(1);
  b.close();
  expect(vi.getTimerCount()).toBe(0);
});

test("retention invalidates only the affected selection on the same response",async()=>{
  const {read,open}=setup();
  const a=open(formal),b=open(dot);
  const partial=sample(project);
  partial.advisory[0].events.shift();
  Object.assign(partial.advisory[0],{trace_complete:false,receipt_sha256:null});
  read.mockResolvedValue(partial);
  await advance(16000);
  expect(read).toHaveBeenCalledTimes(4);
  expect(a.show).toHaveBeenCalledTimes(3);
  expect(a.hide).not.toHaveBeenCalled();
  expect(b.hide).toHaveBeenCalledWith(expect.any(EvidenceChanged));
  expect(b.show).toHaveBeenCalledTimes(1);
  a.close();
});

test("a manual reopening never joins a pending automatic read",async()=>{
  const {read,open}=setup();
  const a=open(formal),b=open(dot);
  let reject!:(reason:string)=>void;
  read.mockReturnValueOnce(new Promise<Report>((_,fail)=>{reject=fail;}));
  await advance(8000);
  b.close();
  const fresh=open(dot);
  await advance(0);
  expect(read).toHaveBeenCalledTimes(4);
  reject("delegations_denied");
  await advance(8000);
  expect(a.hide).toHaveBeenCalledWith("delegations_denied");
  expect(b.hide).not.toHaveBeenCalled();
  expect(fresh.hide).not.toHaveBeenCalled();
  expect(fresh.show).toHaveBeenCalledTimes(2);
  fresh.close();
});

test("one stalled request respects the two original expiration times",async()=>{
  const {read,open}=setup();
  const a=open(formal);
  await advance(3000);
  const b=open(dot);
  let finish!:(r:Report)=>void;
  read.mockReturnValueOnce(new Promise<Report>(done=>{finish=done;}));
  await advance(12000);
  expect(a.hide).toHaveBeenCalledWith(expect.any(AuditExpired));
  expect(b.hide).not.toHaveBeenCalled();
  finish(sample(project));
  await advance(0);
  expect(a.show).toHaveBeenCalledTimes(1);
  expect(b.show).toHaveBeenCalledTimes(2);
  expect(read).toHaveBeenCalledTimes(3);
  b.close();
});

test("a denied check stops both panels without affecting another transport",async()=>{
  const {read,open}=setup(),separate=setup();
  const a=open(formal),b=open(dot),c=separate.open(dot);
  read.mockRejectedValueOnce("delegations_denied");
  await advance(24000);
  expect(read).toHaveBeenCalledTimes(3);
  for (const view of [a,b])expect(view.hide).toHaveBeenCalledWith("delegations_denied");
  expect(c.show).toHaveBeenCalledTimes(4);
  c.close();
  expect(vi.getTimerCount()).toBe(0);
});
