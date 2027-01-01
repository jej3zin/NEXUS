import {createAuditSchedule} from "./auditSchedule";
import {afterEach,beforeEach,expect,test,vi} from "vitest";
import {AuditExpired,EvidenceChanged,watchAudit} from "./auditFreshness";
import {StaleSelection,type Report,type Scope} from "./delegations";

const project="aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa";
const execution="bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb";
const checkpoint="a".repeat(64);
const agent="reviewer",task="review",state="completed";
const dot:Scope={kind:"dot",project,execution,task,agent,state,checkpoint};
const full:Scope={kind:"project",project,checkpoint};
const receipt="c".repeat(64);
function sample():Report {
  return {project_id:project,checkpoint,authorization_to_execute:false,invalid_bindings:0,window_limited:false,
    formal:[{task_key:task,agent,state:"pending",attempts:0,claims_match_attempts:true,events:[],receipt_sha256:null}],
    advisory:[{task_key:task,agent,state,execution_id:execution,checkpoint,checkpoint_matches:true,
      trace_complete:true,agent_revision:0,model_revision:1,receipt_sha256:receipt,
      events:["queued","running","completed"].map((state,id)=>({id,state,timestamp:"2026-12-31T03:04:05.123+00:00"}))}]};
}

beforeEach(()=>{vi.useFakeTimers();});
afterEach(()=>{vi.clearAllTimers();vi.useRealTimers();});
const advance=(ms:number)=>vi.advanceTimersByTimeAsync(ms);

function open(scope:Scope=dot,initial=sample()) {
  const read=vi.fn<()=>Promise<unknown>>().mockResolvedValue(initial);
  const show=vi.fn(),hide=vi.fn();
  const close=watchAudit(scope,createAuditSchedule(read),show,hide);
  return {read,show,hide,close};
}

test("only confirmed reads extend the view and closing ends all checks",async()=>{
  const {read,show,hide,close}=open();
  await advance(7999);
  expect(read).toHaveBeenCalledTimes(1);
  await advance(8001);
  expect(show).toHaveBeenCalledTimes(3);
  close();
  await advance(60000);
  expect(read).toHaveBeenCalledTimes(3);
  expect(hide).not.toHaveBeenCalled();
  expect(vi.getTimerCount()).toBe(0);
});

test.each([dot,full])("retention invalidates a receipt even at the same checkpoint ($kind)",async scope=>{
  const {read,show,hide}=open(scope);
  const partial=sample();
  const row=partial.advisory[0];
  row.events.shift();
  row.trace_complete=false;
  row.receipt_sha256=null;
  read.mockResolvedValue(partial);
  await advance(30000);
  expect(show).toHaveBeenCalledTimes(1);
  expect(hide).toHaveBeenCalledWith(expect.any(EvidenceChanged));
  expect(read).toHaveBeenCalledTimes(2);
});

test("changing an unrelated project total does not invalidate a verified Dot",async()=>{
  const {read,show,hide,close}=open();
  read.mockResolvedValue({...sample(),window_limited:true,advisory_budget:{used:2,limit:5,remaining:3}});
  await advance(8000);
  expect(show).toHaveBeenCalledTimes(2);
  expect(hide).not.toHaveBeenCalled();
  close();
});

test("a Dot leaving the detail window cannot be replaced by another execution",async()=>{
  const {read,show,hide}=open();
  const other=sample();
  other.advisory[0].execution_id=project;
  read.mockResolvedValue(other);
  await advance(8000);
  expect(show).toHaveBeenCalledTimes(1);
  expect(hide).toHaveBeenCalledWith(expect.any(StaleSelection));
});

test("a formal acceptance invalidates the pending view even with the same digest",async()=>{
  const r=sample();
  Object.assign(r.formal[0],{state:"awaiting_review",integrity:"no_handoff",attempts:1,receipt_sha256:receipt});
  const {read,show,hide}=open({kind:"formal",project,task,agent,state:"awaiting_review"},r);
  read.mockResolvedValue({...r,formal:[{...r.formal[0],state:"completed"}]});
  await advance(8000);
  expect(show).toHaveBeenCalledTimes(1);
  expect(hide).toHaveBeenCalledWith(expect.any(StaleSelection));
});

test.each(["delegations_denied","delegations_unavailable"])("no automatic retry after %s",async error=>{
  const {read,show,hide}=open();
  read.mockRejectedValue(error);
  await advance(60000);
  expect(read).toHaveBeenCalledTimes(2);
  expect(show).toHaveBeenCalledTimes(1);
  expect(hide).toHaveBeenCalledWith(error);
});

test.each(["close","timeout"])("late checks cannot republish after %s",async reason=>{
  const {read,show,hide,close}=open();
  let resolve!:(value:Report)=>void;
  read.mockReturnValue(new Promise<Report>(done=>{resolve=done;}));
  await advance(14999);
  expect(read).toHaveBeenCalledTimes(2);
  expect(hide).not.toHaveBeenCalled();
  if(reason==="close")close();
  await advance(1);
  resolve(sample());
  await advance(30000);
  expect(show).toHaveBeenCalledTimes(1);
  if(reason==="timeout")expect(hide).toHaveBeenCalledWith(expect.any(AuditExpired));
  else expect(hide).not.toHaveBeenCalled();
  expect(read).toHaveBeenCalledTimes(2);
});

test("a slow initial read cannot publish after its own deadline",async()=>{
  let resolve!:(value:Report)=>void;
  const read=vi.fn(()=>new Promise<Report>(done=>{resolve=done;}));
  const show=vi.fn(),hide=vi.fn();
  watchAudit(full,createAuditSchedule(read),show,hide);
  await advance(15000);
  resolve(sample());
  await advance(60000);
  expect(hide).toHaveBeenCalledWith(expect.any(AuditExpired));
  expect(hide).toHaveBeenCalledTimes(1);
  expect(read).toHaveBeenCalledTimes(1);
  expect(show).not.toHaveBeenCalled();
});

test("elapsed wall time after sleep invalidates a delayed check before publication",async()=>{
  const {read,show,hide}=open();
  let resolve!:(value:Report)=>void;
  read.mockReturnValue(new Promise<Report>(done=>{resolve=done;}));
  await advance(8000);
  vi.setSystemTime(Date.now()+30000);
  resolve(sample());
  await advance(0);
  expect(hide).toHaveBeenCalledWith(expect.any(AuditExpired));
  expect(show).toHaveBeenCalledTimes(1);
});
