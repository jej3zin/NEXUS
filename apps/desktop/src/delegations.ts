import {validateAudit,type SpecialistAudit} from "./auditChecks";
export type Scope = { project: string } & (
  | { kind: "project"; checkpoint: string }
  | { kind: "formal"; task: string; agent: string; state: string }
  | { kind: "dot"; task: string; agent: string; state: string; execution: string; checkpoint: string }
);

type Event = {id: number; timestamp: string; action?: string; state?: string};
type Entry = {task_key: string; agent: string; state: string; events: Event[]; receipt_sha256: string | null};
type Formal = Entry & {attempts: number; claims_match_attempts: boolean; sources?: string[]; integrity?: string};
type Release = {reason:"cancelled"|"failed"|"interrupted"; at:string; wall_us:number; tokens:number};
type Advisory = Entry & {reservation_retained?:"started"|"unknown"; reservation_release?:Release; usage?: unknown; execution_id: string; checkpoint: string; checkpoint_matches: boolean;
  trace_complete: boolean; agent_revision: number; model_revision: number};
type Balance = {limit:number; used:number; remaining:number; warning:boolean};
export type DotBudget = {released?:number; required_tokens?:Record<string,number>; wall_us?:Balance; tokens?:Balance; held:number; partial:number};
export type Report = {project_id: string; checkpoint: string; authorization_to_execute: false;
  specialist_audit?: SpecialistAudit;
  dot_budget?: DotBudget | null;
  advisory_budget?: {limit:number; used:number; remaining:number} | null;
  formal: Formal[]; advisory: Advisory[]; invalid_bindings?: number; window_limited?: boolean};

// Both project-wide diagnostics are mandatory on the wire, absent in individual views.
type ProjectReport = Report & Required<Pick<Report,"invalid_bindings"|"window_limited">>;

const hash = (v: unknown) => typeof v === "string" && /^[a-f0-9]{64}$/.test(v);
const uuid = (v: unknown) => typeof v === "string" && /^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/.test(v);
const key = (v: unknown) => typeof v === "string" && /^[a-z][a-z0-9-]{0,39}$/.test(v);
const count = (v: number) => Number.isSafeInteger(v) && v >= 0;
const actions = ["claimed","agent_handoff","result_ready","accepted","failed","interrupted","retry_authorized"];
const states = ["queued","running","stopping","completed","failed","interrupted","cancelled"];
function validEntry(row: Entry, dot: boolean) {
  return key(row.task_key) && ["planner","reviewer","archivist"].includes(row.agent)
    && (row.receipt_sha256 === null || hash(row.receipt_sha256))
    && Array.isArray(row.events) && row.events.length <= (dot ? 4 : 2000)
    && row.events.every((e,i) => count(e.id) && (!i || e.id > row.events[i-1].id)
      && typeof e.timestamp === "string" && Number.isFinite(Date.parse(e.timestamp))
      && (dot ? states.includes(e.state ?? "") : actions.includes(e.action ?? "")));
}

export class StaleSelection extends Error {}
export function readDelegations(raw: unknown, scope: Scope): Report {
  const r = raw as ProjectReport;
  if (!r || !uuid(r.project_id) || r.project_id !== scope.project || !hash(r.checkpoint)
      || r.authorization_to_execute !== false || !count(r.invalid_bindings)
      || typeof r.window_limited !== "boolean" || !Array.isArray(r.formal) || r.formal.length > 30
      || !Array.isArray(r.advisory) || r.advisory.length + r.invalid_bindings > 50)
    throw Error("Invalid report");
  const budget = r.advisory_budget;
  if (budget != null && (!count(budget.limit) || budget.limit < 1 || budget.limit > 60
      || !count(budget.used) || budget.used < r.advisory.length + r.invalid_bindings
      || budget.remaining !== Math.max(0, budget.limit - budget.used)))
    throw Error("Invalid project consultation budget");
  const ledger = r.dot_budget;
  if (ledger != null) {
    if (!budget || !count(ledger.held) || !count(ledger.partial) || !count(ledger.released===undefined?0:ledger.released)
        || ledger.held + ledger.partial + (ledger.released??0) > budget.used
        || (!ledger.wall_us && !ledger.tokens)) throw Error("Invalid reservation count");
    for (const key of ["wall_us","tokens"] as const) {
      if (!(key in ledger)) continue;
      const b=ledger[key];
      if (!b || !count(b.limit) || !b.limit || !count(b.used)
          || b.limit > (key==="wall_us" ? 7200000000 : 276480)
          || (key==="wall_us" && b.limit%1000000!==0)
          || b.remaining!==Math.max(0,b.limit-b.used) || b.warning!==(b.used*5>=b.limit*4))
        throw Error("Invalid project resource budget");
    }
  }
  if (scope.kind === "project" && r.checkpoint !== scope.checkpoint) throw new StaleSelection();
  const tasks = new Map<string,string>();
  for (const t of r.formal) {
    const ready = ["completed","awaiting_review"].includes(t.state);
    if (!validEntry(t,false) || "execution_id" in t || tasks.has(t.task_key) || !count(t.attempts)
        || typeof t.claims_match_attempts !== "boolean"
        || !["pending","running","completed","awaiting_review","failed","interrupted","cancelled"].includes(t.state)
        || (ready && !["no_handoff","digest_match","legacy_match","invalid"].includes(t.integrity ?? ""))
        || (t.sources !== undefined && (!Array.isArray(t.sources) || !t.sources.every(key)))
        || (t.receipt_sha256 !== null) !== (ready && t.integrity !== "invalid"))
      throw Error("Invalid task");
    tasks.set(t.task_key,t.agent);
  }
  if (ledger?.tokens) {
    const needs=ledger.required_tokens;
    const roles=new Set(tasks.values());
    if (!needs || typeof needs!=="object" || Array.isArray(needs) || Object.keys(needs).length!==roles.size
        || [...roles].some(role=>!count(needs[role]) || needs[role]<544 || needs[role]>4608))
      throw Error("Invalid specialist token reservation");
  }
  let released=0, retained=0;
  const seen = new Set<string>();
  for (const d of r.advisory) {
    if (!validEntry(d,true) || !uuid(d.execution_id) || seen.has(d.execution_id)
        || tasks.get(d.task_key) !== d.agent || !states.includes(d.state)
        || !hash(d.checkpoint) || d.checkpoint_matches !== (d.checkpoint === r.checkpoint)
        || !count(d.agent_revision) || !count(d.model_revision) || typeof d.trace_complete !== "boolean"
        || (d.receipt_sha256 !== null) !== (d.state === "completed" && d.trace_complete)
        || (d.receipt_sha256 && d.events.map(e=>e.state).join() !== "queued,running,completed"))
      throw Error("Invalid Dot");
    if (d.reservation_retained!==undefined) {
      if (!["started","unknown"].includes(d.reservation_retained) || d.reservation_release!==undefined
          || !["failed","interrupted","cancelled","completed"].includes(d.state)
          || ++retained>(ledger?.held??0))
        throw Error("Invalid retained reservation");
    }
    if (d.reservation_release!==undefined) {
      const x=d.reservation_release;
      if (!x || !["cancelled","failed","interrupted"].includes(x.reason) || x.reason!==d.state
          || d.usage!==undefined || d.receipt_sha256!==null || typeof x.at!=="string"
          || !Number.isFinite(Date.parse(x.at)) || !count(x.wall_us) || !x.wall_us || x.wall_us>120000000
          || !count(x.tokens) || x.tokens<544 || x.tokens>4608)
        throw Error("Invalid reservation release");
      released++;
    }
    seen.add(d.execution_id);
  }
  const totalReleased=ledger?.released??0;
  if (released>totalReleased || (!r.window_limited && totalReleased>released+r.invalid_bindings))
    throw Error("Invalid release total");
  validateAudit(r,new Set(tasks.values()));
  if (scope.kind === "project") return r;
  const matches = (t: Entry) => t.task_key === scope.task && t.agent === scope.agent && t.state === scope.state;
  const formal = scope.kind === "formal" ? r.formal.filter(matches) : [];
  const advisory = scope.kind === "dot" ? r.advisory.filter(d => matches(d)
    && d.execution_id === scope.execution && d.checkpoint === scope.checkpoint) : [];
  if (formal.length + advisory.length !== 1) throw new StaleSelection();
  // Project totals, other executions and retention diagnostics stay in the
  // project view. A disputed measurement must not reappear after filtering.
  const selected:Report={project_id:r.project_id,checkpoint:r.checkpoint,
    authorization_to_execute:false,formal,advisory};
  if (scope.kind==="dot" && r.specialist_audit?.issue) {
    const {usage: _usage,...dot}=advisory[0];
    selected.advisory=[dot];
    selected.specialist_audit={issue:r.specialist_audit.issue,groups:[]};
  }
  return selected;
}
