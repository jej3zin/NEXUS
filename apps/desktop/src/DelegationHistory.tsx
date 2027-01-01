import {ProjectAudit} from "./SpecialistAudit";
import {InferenceUsage} from "./InferenceUsage";
import {dotAdvice} from "./recoveryAdvice";
import {DelegationSummary} from "./DelegationSummary";
import {useLayoutEffect,useRef,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {readDelegations, StaleSelection, type Report, type Scope} from "./delegations";

export function DotBalances({budget}:{budget:Report["dot_budget"]}) {
  if (budget === undefined) return null;
  if (!budget) return <p role="alert">Saldo indisponível. Novas consultas do projeto estão bloqueadas.</p>;
  return <section aria-label="Saldo das consultas de Dots">
    <strong>Consumo e reservas do projeto</strong>
    {(["wall_us","tokens"] as const).map(key=>{
      const b=budget[key];
      if (!b) return null;
      const format=(n:number)=>key==="tokens" ? n.toLocaleString("pt-BR") :
        (n/1000000).toLocaleString("pt-BR",{maximumFractionDigits:6})+" s";
      return <p key={key} role={b.warning?"alert":undefined}>
        {key==="tokens"?"Tokens de entrada e saída":"Tempo"} · {format(b.used)} de {format(b.limit)}.
        {" "}{!b.remaining ? "Limite esgotado." : (b.warning?"Atenção, uso de 80% ou mais. ":"")+"Saldo de "+format(b.remaining)+"."}
      </p>;
    })}
    {budget.tokens && Object.entries(budget.required_tokens??{}).map(([role,need])=>{
      const short=budget.tokens!.remaining<need;
      return <p key={role} role={short?"alert":undefined}>
        {labels[role]} · reserva de {need.toLocaleString("pt-BR")} tokens para contexto e saída.
        {short && " Saldo insuficiente para este perfil."}
      </p>;
    })}
    {!!budget.released && <p>Reservas liberadas antes do envio · {budget.released}. Cada entrada na fila continua contando como consulta.</p>}
    {budget.held>0 && <p>Reservas sem medição final · {budget.held}. O valor integral continua comprometido.</p>}
    {budget.tokens && budget.partial>0 && <p>Consultas com contagem incompleta · {budget.partial}. A reserva de tokens foi mantida.</p>}
  </section>;
}

const labels: Record<string,string> = {
  planner:"Planejador", reviewer:"Revisor", archivist:"Arquivista", pending:"Pendente",
  queued:"Na fila", running:"Em execução", stopping:"Interrupção solicitada", cancelled:"Cancelada",
  failed:"Falha", interrupted:"Interrompida", completed:"Concluída", awaiting_review:"Aguardando revisão",
  claimed:"Tentativa iniciada", agent_handoff:"Repasse registrado", result_ready:"Resultado disponível",
  accepted:"Aceite registrado", retry_authorized:"Nova tentativa autorizada",
  digest_match:"Repasse conferido com as fontes", legacy_match:"Registro antigo conferido por trecho",
  invalid:"Repasse inválido. Confira as fontes antes de prosseguir."
};

function Entries({report,observed}: {report: Report;observed: number}) {
  return <>
    {report.window_limited && <p>Histórico parcial. A consulta cobre até 50 vínculos entre os 2.000 mais recentes.</p>}
    {!!report.invalid_bindings && <p role="alert">Vínculos inconsistentes omitidos no projeto · {report.invalid_bindings}</p>}
    <DelegationSummary report={report} observed={observed}/>
    {!report.formal.length && !report.advisory.length && <p>Nenhuma delegação disponível nesta consulta.</p>}
    {[...report.formal, ...report.advisory].map(row => {
      const dot = "execution_id" in row;
      const guidance=dot?dotAdvice(row):null;
      const problem = ["failed","interrupted"].includes(row.state)
        || (dot ? !row.trace_complete : row.integrity === "invalid" || !row.claims_match_attempts);
      return <details key={dot ? row.execution_id : row.task_key} open={problem}>
        <summary>{dot ? "Dot consultivo" : "Tarefa formal"} · {row.task_key} · {labels[row.agent]} · {labels[row.state]}</summary>
        {dot ? <>
          {guidance && <p>{guidance}</p>}
          <p>Execução · <code>{row.execution_id}</code></p>
          {row.reservation_retained && <p>Reserva integral mantida. {row.reservation_retained==="started"
            ? "O início do envio foi registrado, mas falta a medição final."
            : "Os registros disponíveis não comprovam que a consulta foi interrompida antes do envio."}</p>}
          {row.reservation_release && <p>Reserva liberada antes do envio em{" "}
            <time dateTime={row.reservation_release.at}>{new Date(row.reservation_release.at).toLocaleString("pt-BR")}</time>
            {(!report.dot_budget || report.dot_budget.wall_us) && " · "+(row.reservation_release.wall_us/1000000).toLocaleString("pt-BR",{maximumFractionDigits:6})+" s"}
            {(!report.dot_budget || report.dot_budget.tokens) && " · "+row.reservation_release.tokens.toLocaleString("pt-BR")+" tokens"}
          </p>}
          {!report.specialist_audit?.issue && <InferenceUsage values={[row.usage]}/>}
          <p>Revisão do especialista {row.agent_revision} · revisão do modelo {row.model_revision}</p>
          {!row.checkpoint_matches && <p>O projeto mudou desde esta proposta.</p>}
          <p>Checkpoint original · <code>{row.checkpoint}</code></p>
          {!row.trace_complete && <p>Histórico incompleto. Não há recibo de conclusão disponível.</p>}
        </> : <>
          <p>Tentativas · {row.attempts}</p>
          {!row.claims_match_attempts && <p>O histórico retido diverge da contagem de tentativas.</p>}
          {row.integrity && row.integrity !== "no_handoff" && <p>{labels[row.integrity]}</p>}
          {!!row.sources?.length && <p>Fontes · {row.sources.join(", ")}</p>}
        </>}
        {row.receipt_sha256 && <p>Recibo SHA-256 · <code>{row.receipt_sha256}</code></p>}
        <ol>{row.events.map(e => <li key={e.id}>{labels[(dot ? e.state : e.action)!]} · <time dateTime={e.timestamp}>
          {new Date(e.timestamp).toLocaleString("pt-BR")}</time></li>)}</ol>
      </details>;
    })}
  </>;
}

// Changing selection unmounts the entire request, including any late response.
type Props = {scope: Scope; onUnavailable?:()=>void};
export function DelegationHistory({scope,onUnavailable}: Props) {
  return <Lookup key={JSON.stringify(scope)} scope={scope} onUnavailable={onUnavailable}/>;
}

function Lookup({scope,onUnavailable}: Props) {
  const active=useRef<symbol|null>(null);
  const [snapshot,setSnapshot]=useState<{report:Report; observed:number}|null>(null);
  const [busy,setBusy]=useState(false);
  const [message,setMessage]=useState("");
  const report=snapshot?.report;

  // Discard the local view, not the backend operation. An old completion
  // must not replace a newer read or invalidate another selection's advice.
  function close() {
    active.current=null;
    setSnapshot(null);
    setBusy(false);
    setMessage("");
  }
  useLayoutEffect(()=>{
    function visibility() { if(document.hidden) close(); }
    document.addEventListener("visibilitychange",visibility);
    window.addEventListener("pagehide",close);
    return ()=>{
      active.current=null;
      document.removeEventListener("visibilitychange",visibility);
      window.removeEventListener("pagehide",close);
    };
  },[]);

  async function load() {
    if (active.current || document.hidden) return;
    const request=Symbol();
    active.current=request;
    setBusy(true); setSnapshot(null); setMessage("");
    try {
      const raw = await invoke<unknown>("backend_projects", {
        action:"delegations",project:scope.project,key:"",payload:{}
      });
      if (active.current!==request) return;
      const next=readDelegations(raw,scope);
      const observed=Date.now();
      setSnapshot({report:next,observed});
      setMessage("Consulta local · " + new Date(observed).toLocaleString("pt-BR"));
    } catch (error) {
      if (active.current!==request) return;
      onUnavailable?.();
      if (error instanceof StaleSelection)
        setMessage("Registro alterado ou fora do histórico disponível. Atualize a seleção.");
      else if (error==="delegations_denied")
        setMessage("Acesso à auditoria negado. Verifique as permissões de projetos e especialistas antes de consultar novamente.");
      else if (error==="delegations_unavailable")
        setMessage("Auditoria temporariamente indisponível. Tente consultar novamente em instantes.");
      else
        setMessage("Não foi possível validar a consulta. Verifique a conexão local e tente novamente.");
    } finally {
      if (active.current===request) {
        active.current=null;
        setBusy(false);
      }
    }
  }
  return <section aria-label="Auditoria de delegações" style={{overflowWrap:"anywhere"}}>
    <button type="button" disabled={busy} onClick={()=>void load()}>
      {busy ? "Consultando…" : report ? "Atualizar auditoria" : "Consultar delegações"}
    </button>
    {(busy || report) && <button type="button" onClick={close}>Fechar auditoria</button>}
    <p aria-live="polite">{message}</p>
    {snapshot && report && <>
      <p>Projeto · <code>{report.project_id}</code></p>
      <p>O recibo permite comparar consultas. Uma proposta de Dot não conclui a tarefa formal.</p>
      {scope.kind==="project" && report.advisory_budget && <p>
        <strong>Consultas de Dots no projeto</strong> · {report.advisory_budget.used} de {report.advisory_budget.limit} utilizadas.
        {" "}{report.advisory_budget.remaining === 0 ? "Limite esgotado." : "Restantes · "+report.advisory_budget.remaining+"."}
        {" "}Cada entrada na fila conta, inclusive em caso de falha ou cancelamento. As tentativas formais são separadas.
      </p>}
      {scope.kind==="project" && report.advisory_budget===null &&
        <p role="alert">Contagem de consultas indisponível. Novos encaminhamentos do projeto estão bloqueados.</p>}
      {scope.kind==="project" && (!report.specialist_audit?.issue || report.dot_budget===null) &&
        <DotBalances budget={report.dot_budget}/>}
      {scope.kind==="project" && <ProjectAudit report={report}/>}
      {scope.kind==="dot" && report.specialist_audit?.issue &&
        <p role="alert">Medições ocultas por inconsistência na auditoria do projeto.</p>}
      <Entries report={report} observed={snapshot.observed}/>
    </>}
  </section>;
}
