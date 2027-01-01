import type {AuditSchedule} from "./auditSchedule";
import {readDelegations, StaleSelection, type Report, type Scope} from "./delegations";

const RECHECK_MS = 8_000;
const MAX_AGE_MS = 15_000;
export class AuditExpired extends Error {}
export class EvidenceChanged extends Error {}

// A manual read owns one series of checks. Only an identical, freshly
// authorized view can extend its lifetime. Never silently replace a receipt.
export function watchAudit(
  scope: Scope,
  source: AuditSchedule,
  confirmed: (report: Report, observed: number) => void,
  unavailable: (reason: unknown) => void,
) {
  let closed=false;
  let previous:string|undefined;
  let cancelNext:(()=>void)|undefined;
  let deadline:ReturnType<typeof setTimeout>|undefined;
  let start=Date.now();
  let tick=performance.now();

  function stop() {
    closed=true;
    previous=undefined;
    cancelNext?.();
    cancelNext=undefined;
    clearTimeout(deadline);
  }

  function fail(reason: unknown) {
    if (closed) return;
    stop();
    unavailable(reason);
  }

  function age() {
    // Wall time covers sleep on platforms where the monotonic clock pauses.
    return Math.max(Date.now()-start,performance.now()-tick);
  }

  async function check(read:()=>Promise<unknown>) {
    cancelNext=undefined;
    if (closed) return;
    if (age()>=MAX_AGE_MS) return fail(new AuditExpired());
    const sent=Date.now(), monotonic=performance.now();
    try {
      const raw=await read();
      if (closed) return;
      const report=readDelegations(raw,scope);
      const signature=JSON.stringify(report);
      if (age()>=MAX_AGE_MS) throw new AuditExpired();
      if (previous!==undefined && signature!==previous) throw new EvidenceChanged();
      previous=signature;
      // Count time spent in IPC against the new deadline. An in-flight
      // refresh cannot extend the previous deadline by itself.
      start=sent;
      tick=monotonic;
      clearTimeout(deadline);
      deadline=setTimeout(()=>fail(new AuditExpired()),MAX_AGE_MS-age());
      cancelNext=source.schedule(scope.project,Math.max(1000,RECHECK_MS-age()),check);
      confirmed(report,Date.now());
    } catch (error) {
      fail(error);
    }
  }

  deadline=setTimeout(()=>fail(new AuditExpired()),MAX_AGE_MS);
  void check(()=>source.read(scope.project));
  return stop;
}

export function auditMessage(error: unknown) {
  if (error instanceof StaleSelection)
    return "Registro alterado ou fora do histórico disponível. Atualize a seleção.";
  if (error instanceof EvidenceChanged)
    return "As evidências mudaram. Consulte novamente para conferir o histórico disponível.";
  if (error instanceof AuditExpired)
    return "A confirmação da auditoria expirou. Consulte novamente.";
  if (error==="delegations_denied")
    return "Acesso à auditoria negado. Verifique as permissões de projetos e especialistas antes de consultar novamente.";
  if (error==="delegations_unavailable")
    return "Auditoria temporariamente indisponível. Tente consultar novamente em instantes.";
  return "Não foi possível validar a consulta. Verifique a conexão local e tente novamente.";
}
