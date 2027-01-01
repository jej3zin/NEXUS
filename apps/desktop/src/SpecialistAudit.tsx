import {issues,type SpecialistGroup} from "./auditChecks";
import type {Report} from "./delegations";
import {sumUsage} from "./InferenceUsage";

const names:Record<string,string>={planner:"Planejador",reviewer:"Revisor",archivist:"Arquivista"};
const number=(n:number)=>n.toLocaleString("pt-BR",{maximumFractionDigits:6});
const seconds=(us:number)=>number(us/1000000)+" s";

function Findings({g,report}:{g:SpecialistGroup;report:Report}) {
  const b=report.dot_budget;
  const measured=g.measured+g.partial;
  return <article>
    <h5>{names[g.agent]} · {g.admitted} consultas</h5>
    <p>Em andamento ou na fila · {g.active} · Concluídas · {g.completed} · Falhas · {g.failed} · Interrupções · {g.interrupted} · Cancelamentos · {g.cancelled}</p>
    <p>Tempo medido · {measured?seconds(g.wall_us):"indisponível"} ({measured}/{g.admitted}).
      {" "}Tokens de entrada e saída · {g.measured?number(g.tokens):"indisponíveis"} ({g.measured}/{g.admitted} com os dois contadores).</p>
    {(!!g.held||!!g.partial)&&b&&<p>Reservas incluídas no saldo usado
      {b.wall_us && " · "+seconds(g.reserved_us)}{b.tokens && " · "+number(g.reserved_tokens)+" tokens"}.</p>}
    {g.retained>0 && <p role="alert">Reservas mantidas após o término · {g.retained}. Confira o envio e possíveis efeitos no provedor local antes de repetir a consulta.</p>}
    {g.held>g.retained && <p>Reservas em aberto · {g.held-g.retained}. Aguarde o encerramento e atualize a auditoria.</p>}
    {g.released>0 && <p>Liberações antes do envio · {g.released}. A entrada na fila continua contando.</p>}
    {g.partial>0 && <p>Contagem parcial · {g.partial}. Confira os contadores do provedor. Os tokens dessas chamadas ficam fora da soma medida.</p>}
    {g.unmeasured>0 && <p>Sem medição disponível · {g.unmeasured}. O total só cobre as chamadas registradas.</p>}
    {g.trace_gaps>0 && <p>Históricos incompletos · {g.trace_gaps}. Confirme a sequência de eventos antes de atribuir uma causa.</p>}
    {(g.interrupted+g.failed)>0 && <p>Revise a tarefa atual, a disponibilidade do especialista e o modelo local. Uma nova proposta exige outra revisão e consentimento.</p>}
  </article>;
}

export function ProjectAudit({report}:{report:Report}) {
  const audit=report.specialist_audit;
  if (!audit) return null;
  if (audit.issue) return <p role="alert">Consolidado indisponível. {issues[audit.issue]}</p>;
  if (!audit.groups.length) return null;
  return <section aria-label="Diagnóstico dos especialistas do projeto">
    <h4>Consultas de Dots por especialista</h4>
    <p>Todas as admissões deste projeto, inclusive as que saíram da lista detalhada.
      {" "}{report.dot_budget?"Os totais usam o registro permanente das reservas e medições conciliadas.":
        "O consumo cobre apenas medições ainda disponíveis entre as últimas 2.000 da instalação."}
      {" "}As tentativas formais são contadas separadamente.</p>
    {(report.advisory_budget?.remaining===0 || report.dot_budget?.tokens?.remaining===0 ||
      report.dot_budget?.wall_us?.remaining===0) &&
      <p>Limite atingido. Revise o plano e o orçamento antes de considerar outra consulta.</p>}
    {audit.groups.map(g=><Findings key={g.agent} g={g} report={report}/>)}
  </section>;
}

export function SpecialistAdvice({states,usage}:{states:Record<string,number>;usage:unknown}) {
  const totals=sumUsage([usage]);
  return <>
    {!!(states.stopping||states.pausing) && <p>Aguarde o fim da transição antes de avaliar uma retomada.</p>}
    {!!(states.failed||states.interrupted) && <p>Confira as últimas transições e possíveis efeitos antes de repetir uma tarefa. Para Dots vinculados, consulte a auditoria do projeto e as reservas retidas.</p>}
    {usage!=null && !totals && <p role="alert">Medições inconsistentes. Atualize a consulta e confira o histórico.</p>}
    {totals && (totals.inputSamples<totals.calls||totals.outputSamples<totals.calls) &&
      <p>Há contadores ausentes. Compare apenas as chamadas com dados disponíveis.</p>}
  </>;
}
