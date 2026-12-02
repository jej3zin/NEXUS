import {useRef, useState, type ReactNode} from "react";
import {invoke} from "@tauri-apps/api/core";
import {ModelComparisonReview, type EvolutionReview} from "./ModelComparisonReview";
import {SpectralOverview} from "./SpectralViews";

const tabs = ["Inteligência", "Modelos", "Evolução", "Validação"] as const;
type Tab = (typeof tabs)[number];
type Evidence = {states: Record<string, number>; model_improvement_verified: boolean};
const specialists = [
  {agent: "planner", label: "Planejador"},
  {agent: "archivist", label: "Arquivista"},
  {agent: "reviewer", label: "Revisor"},
];

export function EvolutionPanel({status, version, model, intelligence, models, onForge, onTimeline}: {
  status: string; version?: string; model: string; intelligence: ReactNode; models: ReactNode;
  onForge: () => void; onTimeline: () => void;
}) {
  const [tab, setTab] = useState<Tab>("Inteligência");
  const [reports, setReports] = useState<({label: string; evidence?: Evidence})[]>();
  const [review, setReview] = useState<EvolutionReview>();
  const [reviewError, setReviewError] = useState("");
  const [busy, setBusy] = useState(false);
  const pending = useRef(false);

  async function refresh() {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setReviewError("");
    try {
      const [execution, comparison] = await Promise.all([
        Promise.all(specialists.map(async ({agent, label}) => {
          try {
            const evidence = await invoke<Evidence>("backend_agents", {action: "evidence", agent, goal: "", task: ""});
            return {label, evidence};
          } catch {
            return {label};
          }
        })),
        invoke<EvolutionReview>("backend_evolution_review").catch(() => undefined),
      ]);
      setReports(execution);
      setReview(comparison);
      if (!comparison) setReviewError("A revisão de comparações locais está indisponível.");
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }

  return <>
    <SpectralOverview kind="evolution" title="Inteligência e modelos">
      <dl className="spectral-metrics">
        <div><dt>Backend local</dt><dd>{status}</dd></div>
        <div><dt>Versão em execução</dt><dd>{version ?? "Indisponível"}</dd></div>
        <div><dt>Modelo selecionado no chat</dt><dd>{model || "Nenhum"}</dd></div>
      </dl>
      <div className="timeline-toolbar" role="group" aria-label="Áreas do Núcleo Evolutivo">
        {tabs.map(item => <button type="button" key={item} aria-pressed={tab === item}
          onClick={() => setTab(item)}>{item}</button>)}
      </div>
    </SpectralOverview>
    <div className="foundation-panels" hidden={tab !== "Inteligência"}>{intelligence}</div>
    <div className="foundation-panels" hidden={tab !== "Modelos"}>{models}</div>
    {tab === "Evolução" && <section>
      <h2>Linhagem de gerações</h2>
      <p>NX-001 é a referência inicial. Nenhuma promoção posterior foi comprovada nesta instalação.</p>
      <button type="button" onClick={onForge}>Consultar histórico de versões na Forja</button>
      <button type="button" onClick={onTimeline}>Consultar marcos históricos</button>
    </section>}
    {tab === "Validação" && <section>
      <h2>Evidências de execução</h2>
      <p>As contagens vêm do histórico dos especialistas. A avaliação de melhoria cognitiva exige comparação controlada.</p>
      <button type="button" disabled={busy} onClick={() => void refresh()}>Consultar evidências locais</button>
      {reviewError && <p role="status">{reviewError}</p>}
      {reports && <dl className="spectral-metrics">{reports.map(report => <div key={report.label}>
        <dt>{report.label}</dt>
        {report.evidence ? <>
          <dd>Tarefas concluídas · {report.evidence.states.completed ?? 0}</dd>
          <dd>Falhas · {report.evidence.states.failed ?? 0}</dd>
          <dd>Melhoria cognitiva · {report.evidence.model_improvement_verified ? "Verificada" : "Sem avaliação conclusiva"}</dd>
        </> : <dd>Histórico indisponível</dd>}
      </div>)}</dl>}
      {review && <ModelComparisonReview review={review}/>}
    </section>}
  </>;
}
