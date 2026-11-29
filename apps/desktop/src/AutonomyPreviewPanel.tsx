import { invoke } from "@tauri-apps/api/core";
import { useState } from "react";

const labels = { review: "Revisão", document: "Documentação", verify: "Verificação" };
type StepKind = keyof typeof labels;

type Preview = {
  objective: string;
  estimated_minutes: number;
  budget_minutes: number;
  status: "needs_review" | "over_budget";
  steps: { kind: StepKind; minutes: number; review_question: string }[];
};
type Proposal = { objective: string; budget_minutes: number; steps: { kind: StepKind; minutes: number }[] };
type Revision = { revision: number; proposal: Proposal };

export function AutonomyPreviewPanel() {
  const [objective, setObjective] = useState("");
  const [budget, setBudget] = useState("30");
  const [minutes, setMinutes] = useState<Record<StepKind, string>>({ review: "", document: "", verify: "" });
  const [result, setResult] = useState<Preview | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [revision, setRevision] = useState<Revision | null>();

  const kinds = Object.keys(labels) as StepKind[];
  const steps = kinds.filter(kind => minutes[kind] !== "").map(kind => ({ kind, minutes: Number(minutes[kind]) }));
  const budgetValue = Number(budget);
  const valid = objective.trim() && Number.isInteger(budgetValue) && budgetValue >= 1 && budgetValue <= 120 &&
    steps.length > 0 && steps.every(step => Number.isInteger(step.minutes) && step.minutes >= 1 && step.minutes <= 60);

  async function preview() {
    setBusy(true);
    setResult(null);
    setError("");
    try {
      setResult(await invoke<Preview>("backend_projects", {
        action: "autonomy-preview",
        project: "",
        key: "",
        payload: { objective, budget_minutes: budgetValue, steps },
      }));
    } catch {
      setError("Prévia indisponível. Confira os valores e o Guardian.");
    } finally {
      setBusy(false);
    }
  }

  async function revisionAction(restore = false, proposal?: Proposal) {
    const writing = restore || proposal !== undefined;
    if (writing && !window.confirm(restore ? "Restaurar a revisão anterior como nova versão?" : "Registrar a proposta revisada?")) return;
    setBusy(true);
    setError("");
    try {
      const expected_revision = revision?.revision ?? 0;
      const payload = restore
        ? { expected_revision, revision: expected_revision - 1, confirmed: true }
        : { expected_revision, proposal, confirmed: true };
      setRevision(await invoke<Revision | null>("backend_projects", {
        action: writing ? "autonomy-save" : "autonomy-review",
        project: "",
        key: "",
        payload: writing ? payload : {},
      }));
    } catch {
      setError("Não foi possível consultar ou salvar a revisão. Atualize a revisão e confira o Guardian.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <h2>Revisão de proposta</h2>
      <p>Compare o tempo estimado ao limite antes de decidir se vale executar a proposta.</p>
      <label>Objetivo da proposta <input value={objective} maxLength={500} disabled={busy} onChange={event => setObjective(event.target.value)}/></label>
      <label>Orçamento (minutos) <input type="number" min={1} max={120} value={budget} disabled={busy} onChange={event => setBudget(event.target.value)}/></label>
      {kinds.map(kind => (
        <label key={kind}>{labels[kind]} (minutos, opcional)
          <input type="number" min={1} max={60} value={minutes[kind]} disabled={busy} onChange={event => setMinutes({ ...minutes, [kind]: event.target.value })}/>
        </label>
      ))}
      <button disabled={busy || !valid} onClick={() => void preview()}>{busy ? "Calculando…" : "Revisar proposta"}</button>
      {error && <p role="alert">{error}</p>}
      {result && (
        <>
          <h3>{result.objective}</h3>
          <p role="status">{result.estimated_minutes} de {result.budget_minutes} min. {result.status === "over_budget" ? "Orçamento excedido." : "Aguardando revisão humana."}</p>
          <ul>{result.steps.map(step => <li key={step.kind}>{labels[step.kind]} ({step.minutes} min): {step.review_question}</li>)}</ul>
          <button disabled={busy || revision === undefined || result.status === "over_budget"} onClick={() => void revisionAction(false, {
            objective: result.objective,
            budget_minutes: result.budget_minutes,
            steps: result.steps.map(({ kind, minutes }) => ({ kind, minutes })),
          })}>Registrar proposta revisada</button>
        </>
      )}
      <h3>Revisão registrada</h3>
      <button disabled={busy} onClick={() => void revisionAction()}>Consultar revisão atual</button>
      {revision === null && <p>Nenhuma revisão registrada.</p>}
      {revision && (
        <>
          <p>Revisão {revision.revision}: {revision.proposal.objective}</p>
          <button disabled={busy || revision.revision < 2} onClick={() => void revisionAction(true)}>Restaurar revisão anterior</button>
        </>
      )}
    </section>
  );
}
