import {InferenceUsage} from "./InferenceUsage";
import {dotAdvice} from "./recoveryAdvice";
import {DelegationSummary} from "./DelegationSummary";
import {useEffect,useRef,useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {readDelegations, StaleSelection, type Report, type Scope} from "./delegations";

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
    {report.invalid_bindings > 0 && <p role="alert">Vínculos inconsistentes omitidos no projeto · {report.invalid_bindings}</p>}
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
          <InferenceUsage values={[row.usage]}/>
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
  const mounted=useRef(false);
  useEffect(()=>{mounted.current=true;return ()=>{mounted.current=false;};},[]);
  const [observed,setObserved] = useState(0);
  const [report,setReport] = useState<Report|null>(null);
  const [busy,setBusy] = useState(false);
  const [message,setMessage] = useState("");
  async function load() {
    if (busy) return;
    setBusy(true); setReport(null); setMessage("");
    try {
      const raw = await invoke<unknown>("backend_projects", {
        action:"delegations",project:scope.project,key:"",payload:{}
      });
      setReport(readDelegations(raw,scope));
      const now=Date.now();
      setObserved(now);
      setMessage("Consulta local · " + new Date(now).toLocaleString("pt-BR"));
    } catch (error) {
      if (mounted.current) onUnavailable?.();
      setMessage(error instanceof StaleSelection
        ? "Registro alterado ou fora do histórico disponível. Atualize a seleção."
        : "Consulta indisponível. Verifique o acesso a projetos e especialistas.");
    } finally { setBusy(false); }
  }
  return <section aria-label="Auditoria de delegações" style={{overflowWrap:"anywhere"}}>
    <button type="button" disabled={busy} onClick={()=>void load()}>
      {busy ? "Consultando…" : report ? "Atualizar auditoria" : "Consultar delegações"}
    </button>
    {report && <button type="button" onClick={()=>{setReport(null);setMessage("");}}>Fechar auditoria</button>}
    <p aria-live="polite">{message}</p>
    {report && <>
      <p>Projeto · <code>{report.project_id}</code></p>
      <p>O recibo permite comparar consultas. Uma proposta de Dot não conclui a tarefa formal.</p>
      {scope.kind==="project" && report.advisory_budget && <p>
        <strong>Consultas de Dots no projeto</strong> · {report.advisory_budget.used} de {report.advisory_budget.limit} utilizadas.
        {" "}{report.advisory_budget.remaining === 0 ? "Limite esgotado." : "Restantes · "+report.advisory_budget.remaining+"."}
        {" "}Cada entrada na fila conta, inclusive em caso de falha ou cancelamento. As tentativas formais são separadas.
      </p>}
      {scope.kind==="project" && report.advisory_budget===null &&
        <p role="alert">Contagem de consultas indisponível. Novos encaminhamentos do projeto estão bloqueados.</p>}
      <Entries report={report} observed={observed}/>
    </>}
  </section>;
}
