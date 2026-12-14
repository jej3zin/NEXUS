import { invoke } from "@tauri-apps/api/core";
import { useState } from "react";
import type { ProjectSummary } from "./ProjectsPanel";

const stateNames = {
  supports: "As notas sustentam o critério",
  opposes: "As notas se opõem ao critério",
  conflict: "Há posições opostas na data escolhida",
  insufficient_evidence: "Sem evidência para esta data",
  inactive_project: "Projeto cancelado ou superado",
};
const outcomes = { endorsed: "Favorável", rejected: "Rejeitado", deferred: "Adiado" };
const states = { current: "Fontes atuais", changed: "As fontes mudaram", unavailable: "Fonte indisponível" };
type Outcome = keyof typeof outcomes;
type Note = { id: string; title: string };
type Observation = { note_id: string; stance: "supports" | "opposes"; since: string; until: string | null };
type Proposal = { project_id: string; decision_id: string; criterion: string; as_of: string; observations: Observation[] };
type Review = {
  proposal: Proposal; analysis: { state: keyof typeof stateNames; overlapping_opposition: string[][]; different_periods: string[][] };
  decision_digest: string; objective_digest: string; evidence: Record<string, string>;
};
type Entry = { revision: number; conclusion: Outcome; created_at: string; source_status: keyof typeof states;
  reason: string | null; review: Review | null };
type Context = { project: ProjectSummary; decisions: (Note & { rationale: string })[]; notes: Note[]; history: Entry[]; next: number | null };
type Preview = { review: Review; preview_digest: string; sources: { objective: string; decision: Note & { rationale: string }; notes: (Note & { markdown: string })[] } };

function today() {
  const now = new Date();
  return [now.getFullYear(), String(now.getMonth() + 1).padStart(2, "0"), String(now.getDate()).padStart(2, "0")].join("-");
}

function ReviewSources({ review, notes }: { review: Review; notes: Note[] }) {
  const labels = new Map(notes.map(note => [note.id, note.title]));
  const describe = (pair: string[]) => pair.map(id => labels.get(id) ?? id).join(" / ");
  return <div>
    <p>{stateNames[review.analysis.state]} · {review.proposal.as_of}</p>
    {review.analysis.overlapping_opposition.length > 0 && <p>Oposição em períodos sobrepostos — {review.analysis.overlapping_opposition.map(describe).join(", ")}</p>}
    {review.analysis.different_periods.length > 0 && <p>Posições diferentes em períodos distintos — {review.analysis.different_periods.map(describe).join(", ")}</p>}
    <details><summary>Fontes e versões consultadas</summary>
      <p>Objetivo · <code>{review.objective_digest}</code></p>
      <p>Decisão · <code>{review.decision_digest}</code></p>
      <ul>{review.proposal.observations.map(row => <li key={row.note_id}>
        {labels.get(row.note_id) ?? row.note_id} · {row.stance === "supports" ? "A favor" : "Contra"} · {row.since} até {row.until || "em aberto"} · <code>{review.evidence[row.note_id]}</code>
      </li>)}</ul>
    </details>
  </div>;
}

function ProjectCompass({ project }: { project: string }) {
  const [context, setContext] = useState<Context>();
  const [proposal, setProposal] = useState<Proposal>(() => ({
    project_id: project, decision_id: "", criterion: "", as_of: today(), observations: [],
  }));
  const [preview, setPreview] = useState<Preview>();
  const [outcome, setOutcome] = useState<Outcome>("deferred");
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  function edit(change: Partial<Proposal>) {
    setProposal(previous => ({ ...previous, ...change }));
    setPreview(undefined);
    setMessage("");
    setError("");
  }

  function updateObservation(index: number, change: Partial<Observation>) {
    edit({ observations: proposal.observations.map((item, i) => i === index ? { ...item, ...change } : item) });
  }

  async function load(before?: number) {
    setBusy(true);
    setError("");
    setPreview(undefined);
    try {
      const data = await invoke<Context>("backend_strategic_alignment", { action: "context", project, before });
      if (data.project.id !== project || !Array.isArray(data.history)) throw new Error("Invalid project");
      setContext(previous => ({ ...data, history: before ? [...(previous?.history ?? []), ...data.history] : data.history }));
    } catch {
      setContext(undefined);
      setError("Não foi possível carregar as fontes. Confira o backend e o Guardian.");
    } finally {
      setBusy(false);
    }
  }

  async function analyze() {
    setBusy(true);
    setError("");
    setMessage("");
    try {
      const data = await invoke<Preview>("backend_strategic_alignment", { action: "preview", payload: proposal });
      setPreview(data);
      setOutcome("deferred");
    } catch {
      setPreview(undefined);
      setError("A análise falhou. Confira as datas e recarregue as fontes se uma nota ou decisão mudou.");
    } finally {
      setBusy(false);
    }
  }

  async function save() {
    if (!preview || !reason.trim()) return;
    setBusy(true);
    setError("");
    try {
      const result = await invoke<{ revision: number }>("backend_strategic_alignment", {
        action: "reviews", payload: { proposal, preview_digest: preview.preview_digest, conclusion: outcome, reason, confirmed: true },
      });
      setMessage(`Parecer registrado na revisão ${result.revision}.`);
      setReason("");
      await load();
    } catch {
      setPreview(undefined);
      setError("Gravação sem confirmação. Recarregue o histórico antes de gerar outra prévia.");
    } finally {
      setBusy(false);
    }
  }

  const available = context?.notes.filter(note => !proposal.observations.some(item => item.note_id === note.id)) ?? [];
  const decision = context?.decisions.find(item => item.id === proposal.decision_id);
  const datesValid = proposal.as_of && proposal.observations.every(item => item.since && (!item.until || item.until >= item.since));
  return <fieldset disabled={busy}>
    <button type="button" onClick={() => void load()}>{context ? "Atualizar fontes e histórico" : "Carregar fontes e histórico"}</button>
    {context && <>
      <p>{context.project.objective}</p>
      <label>Decisão do Workspace <select value={proposal.decision_id} onChange={e => edit({ decision_id: e.target.value })}>
        <option value="">Selecionar decisão</option>
        {context.decisions.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}
      </select></label>
      {decision?.rationale && <p>{decision.rationale}</p>}
      <label>Critério de alinhamento <input maxLength={300} value={proposal.criterion} onChange={e => edit({ criterion: e.target.value })}/></label>
      <label>Data da análise <input type="date" value={proposal.as_of} onChange={e => edit({ as_of: e.target.value })}/></label>
      <label>Vincular nota como evidência <select value="" disabled={proposal.observations.length >= 8 || !available.length}
        onChange={e => edit({ observations: [...proposal.observations, { note_id: e.target.value, stance: "supports", since: proposal.as_of, until: null }] })}>
        <option value="">Selecionar nota</option>
        {available.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}
      </select></label>
      {proposal.observations.map((item, index) => <fieldset key={item.note_id}>
        <legend>{context.notes.find(note => note.id === item.note_id)?.title ?? "Nota indisponível"}</legend>
        <label>Posição <select value={item.stance} onChange={e => updateObservation(index, { stance: e.target.value as Observation["stance"] })}>
          <option value="supports">A favor</option><option value="opposes">Contra</option>
        </select></label>
        <label>Desde <input type="date" value={item.since} onChange={e => updateObservation(index, { since: e.target.value })}/></label>
        <label>Até (opcional) <input type="date" min={item.since} value={item.until ?? ""} onChange={e => updateObservation(index, { until: e.target.value || null })}/></label>
        <button type="button" onClick={() => edit({ observations: proposal.observations.filter((_, i) => i !== index) })}>Remover vínculo</button>
      </fieldset>)}
      <button type="button" disabled={!decision || !proposal.criterion.trim() || !datesValid} onClick={() => void analyze()}>Analisar alinhamento</button>
      {preview && <>
        <p>Objetivo consultado · {preview.sources.objective}</p>
        <p>Decisão consultada · {preview.sources.decision.title} · {preview.sources.decision.rationale}</p>
        {preview.sources.notes.map(note => <details key={note.id}><summary>{note.title}</summary><pre>{note.markdown}</pre></details>)}
        <ReviewSources review={preview.review} notes={preview.sources.notes}/>
        <label>Parecer <select value={outcome} onChange={e => setOutcome(e.target.value as Outcome)}>
          {Object.entries(outcomes).map(([key, name]) => <option key={key} value={key} disabled={key === "endorsed" && preview.review.analysis.state !== "supports"}>{name}</option>)}
        </select></label>
        <label>Justificativa <textarea maxLength={1000} value={reason} onChange={e => setReason(e.target.value)}/></label>
        <button type="button" disabled={!reason.trim()} onClick={() => void save()}>Confirmar e registrar parecer</button>
      </>}
      {context.history.length > 0 && <details><summary>Histórico de pareceres</summary>
        <ol>{context.history.map(item => <li key={item.revision}>
          <strong>Revisão {item.revision} · {outcomes[item.conclusion]}</strong> · {states[item.source_status]} · {new Date(item.created_at).toLocaleString()}
          {item.review && <><p>{item.review.proposal.criterion}</p><ReviewSources review={item.review} notes={context.notes}/></>}
          {item.reason && <p>{item.reason}</p>}
        </li>)}</ol>
        {context.next !== null && <button type="button" onClick={() => void load(context.next!)}>Carregar anteriores</button>}
      </details>}
    </>}
    {message && <p role="status">{message}</p>}{error && <p role="alert">{error}</p>}
  </fieldset>;
}

export function StrategicCompassPanel({ projects }: { projects: ProjectSummary[] }) {
  const [project, setProject] = useState("");
  return <section><h3>Bússola estratégica</h3>
    <label>Proposta de projeto <select value={project} onChange={e => setProject(e.target.value)}>
      <option value="">Selecionar projeto</option>{projects.map(item => <option key={item.id} value={item.id}>{item.objective}</option>)}
    </select></label>
    {project && projects.some(item => item.id === project) && <ProjectCompass key={project} project={project}/>}
  </section>;
}
