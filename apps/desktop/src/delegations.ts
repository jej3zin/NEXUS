export type Scope = { project: string } & (
  | { kind: "project"; checkpoint: string }
  | { kind: "formal"; task: string; agent: string; state: string }
  | { kind: "dot"; task: string; agent: string; state: string; execution: string; checkpoint: string }
);

type Event = {id: number; timestamp: string; action?: string; state?: string};
type Entry = {task_key: string; agent: string; state: string; events: Event[]; receipt_sha256: string | null};
type Formal = Entry & {attempts: number; claims_match_attempts: boolean; sources?: string[]; integrity?: string};
type Advisory = Entry & {usage?: unknown; execution_id: string; checkpoint: string; checkpoint_matches: boolean;
  trace_complete: boolean; agent_revision: number; model_revision: number};
export type Report = {project_id: string; checkpoint: string; authorization_to_execute: false;
  advisory_budget?: {limit:number; used:number; remaining:number} | null;
  formal: Formal[]; advisory: Advisory[]; invalid_bindings: number; window_limited: boolean};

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
  const r = raw as Report;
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
  if (scope.kind === "project" && r.checkpoint !== scope.checkpoint) throw new StaleSelection();
  const tasks = new Map<string,string>();
  for (const t of r.formal) {
    const ready = ["completed","awaiting_review"].includes(t.state);
    if (!validEntry(t,false) || tasks.has(t.task_key) || !count(t.attempts)
        || typeof t.claims_match_attempts !== "boolean"
        || !["pending","running","completed","awaiting_review","failed","interrupted","cancelled"].includes(t.state)
        || (ready && !["no_handoff","digest_match","legacy_match","invalid"].includes(t.integrity ?? ""))
        || (t.sources !== undefined && (!Array.isArray(t.sources) || !t.sources.every(key)))
        || (t.receipt_sha256 !== null) !== (ready && t.integrity !== "invalid"))
      throw Error("Invalid task");
    tasks.set(t.task_key,t.agent);
  }
  const seen = new Set<string>();
  for (const d of r.advisory) {
    if (!validEntry(d,true) || !uuid(d.execution_id) || seen.has(d.execution_id)
        || tasks.get(d.task_key) !== d.agent || !states.includes(d.state)
        || !hash(d.checkpoint) || d.checkpoint_matches !== (d.checkpoint === r.checkpoint)
        || !count(d.agent_revision) || !count(d.model_revision) || typeof d.trace_complete !== "boolean"
        || (d.receipt_sha256 !== null) !== (d.state === "completed" && d.trace_complete)
        || (d.receipt_sha256 && d.events.map(e=>e.state).join() !== "queued,running,completed"))
      throw Error("Invalid Dot");
    seen.add(d.execution_id);
  }
  if (scope.kind === "project") return r;
  const matches = (t: Entry) => t.task_key === scope.task && t.agent === scope.agent && t.state === scope.state;
  const formal = scope.kind === "formal" ? r.formal.filter(matches) : [];
  const advisory = scope.kind === "dot" ? r.advisory.filter(d => matches(d)
    && d.execution_id === scope.execution && d.checkpoint === scope.checkpoint) : [];
  if (formal.length + advisory.length !== 1) throw new StaleSelection();
  return {...r,formal,advisory};
}
