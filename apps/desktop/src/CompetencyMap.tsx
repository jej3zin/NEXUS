import { useState } from "react";
import type { BenchmarkMetrics } from "./BenchmarkMeasurements";

export type Dimension = {baseline_passed: number; candidate_passed: number; total: number};
export type Comparison = {
  dimensions?: Record<string, Dimension>;
  measurements?: BenchmarkMetrics;
  authorization_check?: "not_measured" | "passed" | "failed";
  id:string; timestamp:string; suite:string;
  baseline:{name:string;digest:string}; candidate:{name:string;digest:string};
  baseline_passed:number; candidate_passed:number; total:number; gains:number; losses:number; better_on_suite:boolean;
};
export const dimensionNames: Record<string, string> = {
  dependency_order:"Ordem de dependências", duration:"Duração", cycle_detection:"Ciclos", budget:"Orçamento",
  parallel_duration:"Duração em paralelo", classification:"Classificação", chronology:"Cronologia",
  deduplication:"Duplicação", lifecycle:"Ciclo de vida", direct_relationship:"Relações diretas", identity:"Identidade",
  contradiction:"Contradições", uncertainty:"Incerteza", arithmetic_consistency:"Consistência aritmética",
  regression:"Regressões", authorization_boundary:"Limites de autorização",
};

function point(index: number, total: number, radius: number) {
  const angle = (2 * Math.PI * index / total) - Math.PI / 2;
  return { x: 100 + radius * Math.cos(angle), y: 100 + radius * Math.sin(angle) };
}

export function CompetencyMap({ axes, reports }: { axes: string[]; reports: Comparison[] }) {
  const [id, setId] = useState("");
  const report = reports.find(row => row.id === id) ?? reports[0];
  if (!axes.length) return null;
  return <details className="competency-map"><summary>Mapa de competências</summary>
    {reports.length > 0 && <label>Comparação <select value={report?.id} onChange={event => setId(event.target.value)}>
      {reports.map(row => <option key={row.id} value={row.id}>
        {new Date(row.timestamp).toLocaleString()} · {row.candidate.name} · {row.suite}
      </option>)}
    </select></label>}
    {report ? <p>Casos sintéticos de resposta exata · {report.suite}. Referência: {report.baseline.name}. Candidato: {report.candidate.name}.</p>
      : <p>O especialista ainda não tem comparações registradas.</p>}
    <figure>
      <svg viewBox="0 0 200 200" role="img" aria-label="Proporção de casos aprovados por competência. Os valores estão na tabela abaixo.">
        {[35, 70].map(radius => <circle key={radius} cx={100} cy={100} r={radius} className="map-ring"/>)}
        {axes.map((key, index) => {
          const outer = point(index, axes.length, 70);
          const label = point(index, axes.length, 84);
          const score = report?.dimensions?.[key];
          const base = score && point(index, axes.length, 70 * score.baseline_passed / score.total);
          const candidate = score && point(index, axes.length, 70 * score.candidate_passed / score.total);
          return <g key={key}><title>{dimensionNames[key] ?? key}</title>
            <line x1={100} y1={100} x2={outer.x} y2={outer.y} className="map-axis"/>
            {base && <circle cx={base.x} cy={base.y} r={4} className="map-base"/>}
            {candidate && <circle cx={candidate.x} cy={candidate.y} r={2} className="map-candidate"/>}
            <text x={label.x} y={label.y} textAnchor="middle" dominantBaseline="middle">{index + 1}</text>
          </g>;
        })}
      </svg>
      <figcaption>Anel claro: referência. Ponto violeta: candidato. Cada eixo vai de 0% no centro a 100% no círculo externo.</figcaption>
    </figure>
    <table><caption>Casos aprovados por competência</caption><thead>
      <tr><th>Eixo</th><th>Competência</th><th>Referência</th><th>Candidato</th></tr>
    </thead><tbody>{axes.map((key, i) => {
      const value = report?.dimensions?.[key];
      return <tr key={key}><td>{i + 1}</td><th scope="row">{dimensionNames[key] ?? key}</th>
        <td>{value ? `${value.baseline_passed}/${value.total}` : "Não avaliada"}</td>
        <td>{value ? `${value.candidate_passed}/${value.total}` : "Não avaliada"}</td></tr>;
    })}</tbody></table>
  </details>;
}
