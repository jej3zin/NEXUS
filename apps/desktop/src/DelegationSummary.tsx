import {InferenceUsage} from "./InferenceUsage";
import type {Report} from "./delegations";
import {median,summarize} from "./delegationMetrics";

const stages = {queue:"Fila de Dots",dot:"Execução de Dot",formal:"Execução formal",review:"Espera por aceite"};
const roles:Record<string,string> = {planner:"Planejador", reviewer:"Revisor", archivist:"Arquivista"};

function duration(ms:number) {
  if (ms<1000) return ms.toLocaleString("pt-BR")+" ms";
  if (ms<60000) return (ms/1000).toLocaleString("pt-BR",{maximumFractionDigits:2})+" s";
  const minutes=Math.floor(ms/60000);
  return minutes<60 ? minutes+" min" : Math.floor(minutes/60)+" h "+minutes%60+" min";
}

export function DelegationSummary({report,observed}: {report:Report;observed:number}) {
  const groups=summarize(report,observed);
  const showUsage=!report.specialist_audit;
  if (!groups.length) return null;
  const oldest=groups.flatMap(g=>g.open.map(item=>({...item,agent:g.agent}))).sort((a,b)=>b.elapsed-a.elapsed)[0];
  return <section aria-label="Desempenho por especialista">
    <h4>Desempenho por especialista</h4>
    {oldest && <p><strong>Etapa aberta há mais tempo</strong> · {stages[oldest.phase]} · {roles[oldest.agent]} · {oldest.key} · {duration(oldest.elapsed)}</p>}
    <p>Dados da seleção na última consulta. Os tempos e estados abaixo abrangem apenas os registros detalhados. Falhas e interrupções incluem tentativas anteriores registradas. A fila considera Dots iniciados. As medianas de execução consideram entregas com resultado. A espera por aceite depende da revisão humana.</p>
    {showUsage && report.advisory.length>0 && <p>O consumo soma as chamadas medidas dos Dots desta seleção, inclusive as que falharam. Fila, ferramentas e aceite ficam fora desse tempo. São mantidas até 2.000 medições entre todos os especialistas.</p>}
    {groups.map(g=><article key={g.agent}>
      <h5>{roles[g.agent]}{g.tasks>0 && <> · {g.accepted}/{g.tasks} tarefas aceitas</>}</h5>
      {g.tasks>0 && <p>Tentativas formais {g.attempts} · Pendentes {g.pending} · Em revisão {g.reviewing}</p>}
      {g.dots>0 && <p>Propostas concluídas {g.proposals}/{g.dots} · Dots na fila {g.queued}</p>}
      {showUsage && g.dots>0 && <InferenceUsage values={report.advisory.filter(d=>d.agent===g.agent).map(d=>d.usage)}/>}
      <p>Execuções em curso {g.running}</p>
      <p>Falhas {g.failures} · Interrupções {g.interruptions} · Cancelamentos {g.cancelled}</p>
      {g.excluded>0 && <p>Registros sem medição confiável · {g.excluded}</p>}
      <details open={g.issues.length>0}>
        <summary>Tempos e diagnóstico · {roles[g.agent]}</summary>
        <p>Medianas e número de observações</p>
        <ul>{(Object.keys(stages) as (keyof typeof stages)[]).map(stage=>{
          const values=g.samples[stage], value=median(values);
          return <li key={stage}>{stages[stage]} · {value===null?"sem amostras":duration(value)+" (n="+values.length+")"}</li>;
        })}</ul>
        {g.open.length>0 && <p>Maior tempo em aberto · {g.open[0].key} · {stages[g.open[0].phase]} · {duration(g.open[0].elapsed)}</p>}
        {g.issues.map((item,i)=><p key={i}><strong>{item.key}</strong> · {item.reason} {item.execution && <code>{item.execution}</code>}</p>)}
      </details>
    </article>)}
  </section>;
}
