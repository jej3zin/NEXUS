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

export function AutonomyPreviewPanel() {
  const [objective, setObjective] = useState("");
  const [budget, setBudget] = useState("30");
  const [minutes, setMinutes] = useState<Record<StepKind, string>>({ review: "", document: "", verify: "" });
  const [result, setResult] = useState<Preview | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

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
        </>
      )}
    </section>
  );
}
