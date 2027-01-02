import type {Report} from "./delegations";

type Task = Report["formal"][number];
type Dot = Report["advisory"][number];
type Phase = "queue" | "dot" | "formal" | "review";
type OpenStage = {phase: Phase; key: string; elapsed: number};
type Issue = {key: string; execution?: string; reason: string};

function group(agent: string) {
  return {agent, tasks:0, attempts:0, accepted:0, pending:0, reviewing:0, dots:0, proposals:0,
    queued:0, running:0, cancelled:0, failures:0, interruptions:0, excluded:0,
    samples:{queue:[], dot:[], formal:[], review:[]} as Record<Phase,number[]>,
    open:[] as OpenStage[], issues:[] as Issue[]};
}
type Group = ReturnType<typeof group>;

export function median(values: number[]) {
  if (!values.length) return null;
  const ordered = [...values].sort((a,b)=>a-b);
  const middle = Math.floor(ordered.length/2);
  return (ordered[middle] + ordered[Math.floor((ordered.length-1)/2)]) / 2;
}

function issue(g: Group, row: Task|Dot, reason: string) {
  g.issues.push({key:row.task_key, execution:"execution_id" in row ? row.execution_id : undefined, reason});
}

function exclude(g: Group, row: Task|Dot) {
  g.excluded++;
  issue(g,row,"Tempos omitidos por histórico incompleto, inconsistente ou relógio divergente.");
}

// Formal tasks may have a failed or interrupted first attempt. Pair only the
// final successful result with its own claim, never with an earlier attempt.
function formal(g: Group, t: Task, now: number) {
  g.tasks++;
  g.attempts+=t.attempts;
  if (t.state==="completed") g.accepted++;
  if (t.state==="pending") g.pending++;
  if (t.state==="awaiting_review") g.reviewing++;
  if (t.state==="running") g.running++;
  if (t.state==="cancelled") g.cancelled++;
  const actions=t.events.map(e=>e.action);
  for (const status of ["failed","interrupted"]) {
    const n=actions.filter(a=>a===status).length;
    // A paused project can interrupt a claim without a per-task event.
    const total=n+Number(t.state===status && actions.at(-1)!==status);
    if (!total) continue;
    if (status==="failed") g.failures+=total;
    else g.interruptions+=total;
    issue(g,t,(status==="failed"?"Falha na execução formal":"Interrupção formal")+" · "+total+
      (t.state==="completed"?" · tarefa aceita depois":""));
  }
  if (t.integrity==="invalid") {
    issue(g,t,"Repasse inválido. Confira os resultados das tarefas de origem.");
    g.excluded++;
    return;
  }
  const times=t.events.map(e=>Date.parse(e.timestamp));
  if (!t.claims_match_attempts || actions.filter(a=>a==="claimed").length!==t.attempts
      || !ordered(times,now)) return exclude(g,t);
  const start=actions.lastIndexOf("claimed");
  if (t.state==="running") {
    if (start<0 || start!==actions.length-1) return exclude(g,t);
    g.open.push({phase:"formal",key:t.task_key,elapsed:now-times[start]});
  }
  if (t.state!=="completed" && t.state!=="awaiting_review") return;
  const done=t.state==="completed";
  const end=actions.length-(done?2:1);
  if (start<0 || actions[end]!=="result_ready" || (done && actions.at(-1)!=="accepted")
      || !(end===start+1 || (end===start+2 && actions[start+1]==="agent_handoff")))
    return exclude(g,t);
  g.samples.formal.push(times[end]-times[start]);
  if (done) g.samples.review.push(times[end+1]-times[end]);
  else g.open.push({phase:"review",key:t.task_key,elapsed:now-times[end]});
}

function ordered(times:number[],now:number) {
  return times.every((t,i)=>Number.isFinite(t) && t<=now && (!i || times[i-1]<=t));
}

function advisory(g: Group, d: Dot, now: number) {
  g.dots++;
  if (d.state==="completed") g.proposals++;
  if (d.state==="queued") g.queued++;
  if (d.state==="running") g.running++;
  if (d.state==="cancelled") g.cancelled++;
  const states=d.events.map(e=>e.state);
  const times=d.events.map(e=>Date.parse(e.timestamp));
  const complete=d.trace_complete && states[0]==="queued" && states.at(-1)===d.state && ordered(times,now);
  if (d.state==="failed" || d.state==="interrupted") {
    if (d.state==="failed") g.failures++;
    else g.interruptions++;
    const stage=!complete ? "etapa indeterminada" : states.includes("stopping") ? "durante a parada"
      : states.includes("running") ? "durante a execução" : "antes do início";
    issue(g,d,(d.state==="failed"?"Falha":"Interrupção")+" do Dot · "+stage);
  }
  if (!complete) return exclude(g,d);
  if (d.state==="queued") g.open.push({phase:"queue",key:d.task_key,elapsed:now-times[0]});
  if (states[1]==="running") {
    g.samples.queue.push(times[1]-times[0]);
    if (d.state==="completed") g.samples.dot.push(times[2]-times[1]);
    if (d.state==="running") g.open.push({phase:"dot",key:d.task_key,elapsed:now-times[1]});
  }
}

export function summarize(report: Report, now: number) {
  const groups=new Map<string,Group>();
  function get(agent:string) {
    if (!groups.has(agent)) groups.set(agent,group(agent));
    return groups.get(agent)!;
  }
  for (const t of report.formal) formal(get(t.agent),t,now);
  for (const d of report.advisory) advisory(get(d.agent),d,now);
  for (const g of groups.values()) g.open.sort((a,b)=>b.elapsed-a.elapsed);
  return [...groups.values()];
}
