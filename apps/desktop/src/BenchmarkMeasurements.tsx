type Measurements = {
  samples: { wall_ms: number; output_tokens: number | null; eval_ns: number | null }[];
  median_wall_ms: number; min_wall_ms: number; max_wall_ms: number;
  reported_tokens_per_second: number | null; samples_with_token_counters: number;
};
export type BenchmarkMetrics = {
  version: number; provider: string; fixture_sha256: string; system: string; architecture: string;
  logical_cpus: number | null; host_ram_bytes: number | null; baseline: Measurements; candidate: Measurements;
  warmup_runs: number; repetitions_per_case: number;
};
const format = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 2 });

export function BenchmarkMeasurements({ metrics }: { metrics: BenchmarkMetrics }) {
  if (metrics.version !== 1) return null;
  return <details><summary>Medições da comparação</summary>
    <p>{metrics.provider === "ollama" ? "Ollama local" : "Provedor de teste"} · {metrics.system} · {metrics.architecture}
      {metrics.logical_cpus != null && ` · ${metrics.logical_cpus} CPUs lógicas`}
      {metrics.host_ram_bytes != null && ` · ${format.format(metrics.host_ram_bytes / 2 ** 30)} GiB de RAM instalada`}</p>
    <p>Aquecimentos: {metrics.warmup_runs}. Repetições por caso: {metrics.repetitions_per_case}.</p>
    <table><caption>Latência de cada consulta e taxa de geração informada pelo provedor</caption>
      <thead><tr><th>Modelo</th><th>Amostras</th><th>Mediana (ms)</th><th>Mín. – máx. (ms)</th><th>Tokens/s</th></tr></thead>
      <tbody>{(["baseline", "candidate"] as const).map(key => {
        const row = metrics[key];
        return <tr key={key}><th scope="row">{key === "baseline" ? "Referência" : "Candidato"}</th>
          <td>{row.samples.length}</td><td>{format.format(row.median_wall_ms)}</td>
          <td>{format.format(row.min_wall_ms)} – {format.format(row.max_wall_ms)}</td>
          <td>{row.reported_tokens_per_second == null ? "Indisponível" :
            `${format.format(row.reported_tokens_per_second)} (${row.samples_with_token_counters}/${row.samples.length} amostras)`}</td></tr>;
      })}</tbody></table>
    <p>SHA-256 dos casos: <code>{metrics.fixture_sha256}</code></p>
  </details>;
}
