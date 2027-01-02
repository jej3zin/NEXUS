import type {Report} from "./delegations";

const fields=["admitted","active","completed","failed","interrupted","cancelled","trace_gaps",
  "measured","partial","unmeasured","held","retained","released","wall_us","tokens",
  "reserved_us","reserved_tokens"] as const;
type Field=typeof fields[number];
export type SpecialistGroup={agent:string}&Record<Field,number>;
export const issues={
  admissions:"A contagem de consultas não pôde ser confirmada. Confira as entradas na fila e o limite do projeto.",
  binding:"Há divergência entre vínculo, tarefa ou eventos. Confira o especialista e o histórico original.",
  dispatch:"O estado do envio diverge da reserva. Confirme se a chamada chegou ao provedor antes de repetir.",
  usage:"As medições divergem da execução ou da reserva. Compare os contadores locais antes de usar os totais.",
  ledger:"As reservas não conferem com o saldo. Preserve os registros e revise a auditoria antes de delegar."
};
export type SpecialistAudit={issue:keyof typeof issues|null; groups:SpecialistGroup[]};

export function validateAudit(r:Report,roles:Set<string>) {
  const audit=r.specialist_audit;
  if (audit===undefined) return;
  if (!audit || !Array.isArray(audit.groups) || audit.groups.length>3) throw Error("Invalid audit");
  if (audit.issue!==null) {
    if (typeof audit.issue!=="string" || !Object.hasOwn(issues,audit.issue) || audit.groups.length)
      throw Error("Invalid audit issue");
    return;
  }
  const budget=r.dot_budget;
  if (!r.advisory_budget || budget===null || r.invalid_bindings) throw Error("Unverified audit");
  const seen=new Set<string>();
  for (const g of audit.groups) {
    if (!g || !roles.has(g.agent) || seen.has(g.agent)
        || !fields.every(k=>Number.isSafeInteger(g[k]) && g[k]>=0)
        || !g.admitted || g.admitted>60 || g.trace_gaps>g.admitted
        || g.active+g.completed+g.failed+g.cancelled+g.interrupted!==g.admitted
        || g.measured+g.partial+g.unmeasured+g.held+g.released!==g.admitted
        || g.retained>g.held || g.held-g.retained>g.active
        || g.released>g.failed+g.cancelled+g.interrupted || g.released+g.retained>g.admitted-g.active
        || g.wall_us<g.measured+g.partial || g.wall_us>(g.measured+g.partial)*86400000000
        || g.tokens>g.measured*1049088 || g.reserved_us<g.held || g.reserved_us>g.held*120000000
        || (budget ? g.unmeasured>0 : g.held+g.released+g.reserved_tokens>0)
        || (budget && g.reserved_tokens<(g.held+g.partial)*544)
        || g.reserved_tokens>g.held*4608+g.partial*1049088)
      throw Error("Inconsistent specialist totals");
    seen.add(g.agent);
    const dots=r.advisory.filter(d=>d.agent===g.agent);
    const covers=(observed:number,total:number)=>r.window_limited?observed<=total:observed===total;
    if (!covers(dots.length,g.admitted) || !covers(dots.filter(d=>!d.trace_complete).length,g.trace_gaps)
        || !covers(dots.filter(d=>d.reservation_release).length,g.released)
        || !covers(dots.filter(d=>d.reservation_retained).length,g.retained)
        || !(["failed","completed","interrupted","cancelled"] as const).every(
          key=>covers(dots.filter(d=>d.state===key).length,g[key])))
      throw Error("Inconsistent specialist history");
  }
  const sum=(key:Field)=>audit.groups.reduce((n,g)=>n+g[key],0);
  if (sum("admitted")!==r.advisory_budget.used || sum("admitted")>r.advisory_budget.limit
      || r.advisory.some(d=>!seen.has(d.agent))
      || (budget && (sum("held")!==budget.held || sum("partial")!==budget.partial || sum("released")!==budget.released))
      || (budget?.wall_us && sum("wall_us")+sum("reserved_us")!==budget.wall_us.used)
      || (budget?.tokens && sum("tokens")+sum("reserved_tokens")!==budget.tokens.used))
    throw Error("Inconsistent project totals");
}
