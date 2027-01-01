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
  function open(scope:Scope,retry=false) {
    const show=vi.fn(),hide=vi.fn(),checking=vi.fn();
    return {show,hide,checking,close:watchAudit(scope,schedule,show,hide,{retry,checking})};
  }
  return {read,open};
}

beforeEach(()=>{vi.useFakeTimers();});
afterEach(()=>{vi.clearAllTimers();vi.useRealTimers();});
const advance=(ms:number)=>vi.advanceTimersByTimeAsync(ms);

test.each(["delegations_unavailable","delegations_denied"])("manual %s clears older evidence and pending reads only in its project and transport",async error=>{
  const {read,open}=setup(),separate=setup();
  const a=open(formal),b=open({...dot,project:other}),c=separate.open(dot);
  await advance(0);
  let finish!:(r:Report)=>void;
  read.mockReturnValueOnce(new Promise<Report>(done=>{finish=done;}));
  const pending=open(dot);
  read.mockRejectedValueOnce(error);
  const failed=open(dot);
  await advance(0);
  finish(sample(project));
  await advance(16000);
  for(const view of [a,pending,failed]){
    expect(view.hide).toHaveBeenCalledExactlyOnceWith(error);
  }
  expect(a.show).toHaveBeenCalledTimes(1);
  expect(pending.show).not.toHaveBeenCalled();
  expect(read).toHaveBeenCalledTimes(6);
  for(const view of [b,c]){
    expect(view.show).toHaveBeenCalledTimes(3);
    expect(view.hide).not.toHaveBeenCalled();
    view.close();
  }
  expect(vi.getTimerCount()).toBe(0);
});

test("an unconfirmed recheck cannot protect an older receipt from a manual 503",async()=>{
  const {read,open}=setup();
  const a=open(formal);
  await advance(7000);
  let reject!:(error:string)=>void,finish!:(r:Report)=>void;
  read.mockReturnValueOnce(new Promise<Report>((_,fail)=>{reject=fail;}));
  open(dot);
  read.mockReturnValueOnce(new Promise<Report>(done=>{finish=done;}));
  await advance(1000);
  expect(a.checking).toHaveBeenCalledTimes(1);
  reject("delegations_unavailable");
  await advance(0);
  expect(a.hide).toHaveBeenCalledWith("delegations_unavailable");
  finish(sample(project));
  await advance(0);
  expect(a.show).toHaveBeenCalledTimes(1);
  expect(vi.getTimerCount()).toBe(0);
});

test("two explicit retries share a fresh read and validate their own selections",async()=>{
  const {read,open}=setup();
  const a=open(formal,true);
  await advance(100);
  const b=open(dot,true);
  const updated=sample(project);
  updated.advisory=[];
  read.mockResolvedValueOnce(updated);
  await advance(99);
  expect(read).not.toHaveBeenCalled();
  await advance(1);
  expect(read).toHaveBeenCalledTimes(1);
  expect(a.show).toHaveBeenCalledTimes(1);
  expect(b.show).not.toHaveBeenCalled();
  expect(b.hide).toHaveBeenCalledTimes(1);
  a.close();
  expect(vi.getTimerCount()).toBe(0);
});

test("closing cancels queued retries and repeated 503 never loops",async()=>{
  const {read,open}=setup();
  const a=open(formal,true),b=open(dot,true);
  a.close(); b.close();
  await advance(1000);
  expect(read).not.toHaveBeenCalled();
  read.mockRejectedValue("delegations_unavailable");
  const c=open(dot,true),d=open(formal,true);
  await advance(60000);
  expect(read).toHaveBeenCalledTimes(1);
  for(const view of [c,d])expect(view.hide).toHaveBeenCalledExactlyOnceWith("delegations_unavailable");
  expect(vi.getTimerCount()).toBe(0);
});

test("a retry after dispatch gets its own read and survives the earlier 503",async()=>{
  const {read,open}=setup();
  let reject!:(error:string)=>void;
  read.mockReturnValueOnce(new Promise<Report>((_,fail)=>{reject=fail;}));
  const a=open(formal,true);
  await advance(200);
  const b=open(dot,true);
  await advance(200);
  expect(read).toHaveBeenCalledTimes(2);
  reject("delegations_unavailable");
  await advance(0);
  expect(a.hide).toHaveBeenCalledWith("delegations_unavailable");
  expect(b.hide).not.toHaveBeenCalled();
  expect(b.show).toHaveBeenCalledTimes(1);
  b.close();
  expect(vi.getTimerCount()).toBe(0);
});

test("a closed read cannot invalidate a sibling when its late error arrives",async()=>{
  const {read,open}=setup();
  const a=open(formal);
  await advance(0);
  let reject!:(error:string)=>void;
  read.mockReturnValueOnce(new Promise<Report>((_,fail)=>{reject=fail;}));
  const b=open(dot);
  b.close();
  reject("delegations_denied");
  await advance(8000);
  expect(a.show).toHaveBeenCalledTimes(2);
  expect(a.hide).not.toHaveBeenCalled();
  expect(b.hide).not.toHaveBeenCalled();
  a.close();
  expect(vi.getTimerCount()).toBe(0);
});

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
