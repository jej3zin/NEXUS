type Model = {name: string; digest: string};
type Run = {
  id: string; agent: string; timestamp: string; suite_digest: string; elapsed_ms: number;
  baseline_passed: number; candidate_passed: number; total: number; gains: number; losses: number;
  baseline_budget_exhausted: number; candidate_budget_exhausted: number;
  profile_revision: number; options: {num_ctx: number; num_thread: number; num_predict: number; seed: number};
};
type Comparison = {
  baseline: Model; candidate: Model; provider_version: string; system: string; architecture: string;
  comparison_status: string; specialists: string[]; runs: Run[];
};
export type EvolutionReview = {
  generation: string; criteria: string; unverified_gates: string[];
  disregarded_reports: number; comparisons: Comparison[];
};

const results: Record<string, string> = {
  regression_observed: "Regressão observada", incomplete_coverage: "Cobertura incompleta",
  inconsistent_options: "Opções divergentes entre execuções", no_gain_observed: "Nenhum ganho observado",
  preliminary_gain: "Ganho preliminar nos casos da suíte",
};
const gates: Record<string, string> = {
  release_regression: "Regressão vinculada ao executável da versão",
  guardian_audit: "Auditoria do Guardian na versão candidata",
  memory_integrity: "Integridade e recuperação das memórias",
  runtime_compatibility: "Compatibilidade operacional no equipamento alvo",
  integration_authorization: "Autorização explícita de integração",
};
const names: Record<string, string> = {planner: "Planejador", archivist: "Arquivista", reviewer: "Revisor"};

export function ModelComparisonReview({review}: {review: EvolutionReview}) {
  return <div>
    <h3>Comparações de modelos</h3>
    <p>Geração de referência · {review.generation} · Critério · <code>{review.criteria}</code></p>
    <p>A revisão consulta as 100 avaliações locais mais recentes. A promoção exige evidência da versão candidata.</p>
    {review.disregarded_reports > 0 && <p>{review.disregarded_reports} comparações sem metodologia ou perfil compatível.</p>}
    {review.comparisons.length === 0 && <p>Nenhuma comparação compatível registrada.</p>}
    {review.comparisons.map(item => <details key={JSON.stringify([
      item.baseline.name, item.baseline.digest, item.candidate.name, item.candidate.digest,
      item.provider_version, item.system, item.architecture,
    ])} className="timeline-record">
      <summary>{item.baseline.name} → {item.candidate.name} · {results[item.comparison_status] ?? item.comparison_status}</summary>
      <dl className="spectral-metrics">
        <div><dt>Referência</dt><dd><code>{item.baseline.digest}</code></dd></div>
        <div><dt>Candidato</dt><dd><code>{item.candidate.digest}</code></dd></div>
        <div><dt>Ambiente relatado</dt><dd>Ollama {item.provider_version} · {item.system} · {item.architecture}</dd></div>
        <div><dt>Especialistas cobertos</dt><dd>{item.specialists.map(agent => names[agent] ?? agent).join(", ")}</dd></div>
      </dl>
      <ul>{item.runs.map(run => <li key={run.id} className="timeline-record">
        <strong>{names[run.agent] ?? run.agent}</strong>{" · "}
        <time dateTime={run.timestamp}>{new Date(run.timestamp).toLocaleString("pt-BR")}</time>
        <p>{run.baseline_passed}/{run.total} → {run.candidate_passed}/{run.total} · {run.gains} ganhos · {run.losses} regressões</p>
        <p>Limite de saída atingido · referência {run.baseline_budget_exhausted} · candidato {run.candidate_budget_exhausted}</p>
        <p>Solicitado · contexto {run.options.num_ctx} · threads {run.options.num_thread} · saída {run.options.num_predict} · semente {run.options.seed}</p>
        <p>Duração observada · {(run.elapsed_ms / 1000).toFixed(1)} s · revisão do perfil {run.profile_revision}</p>
        <p>Execução · <code>{run.id}</code></p>
        <p>SHA-256 da suíte · <code>{run.suite_digest}</code></p>
      </li>)}</ul>
    </details>)}
    <h3>Evidências ainda necessárias para promoção</h3>
    <ul>{review.unverified_gates.map(gate => <li key={gate}>{gates[gate] ?? gate}</li>)}</ul>
  </div>;
}
