import {useMemo} from "react";

type Step = {
  key: string;
  state: string;
  ready: boolean;
  definition: {title: string; depends_on: string[]};
};
type Event = {id: number; task_key: string | null; action: string; timestamp: string};

function getLanes(tasks: Step[]) {
  const levels = new Map<string, number>();
  let remaining = [...tasks];
  while (remaining.length) {
    const ready = remaining.filter(task => task.definition.depends_on.every(dependency => levels.has(dependency)));
    if (!ready.length) break;
    for (const task of ready) {
      const dependencies = task.definition.depends_on.map(dependency => levels.get(dependency)!);
      levels.set(task.key, dependencies.length ? Math.max(...dependencies) + 1 : 0);
    }
    remaining = remaining.filter(task => !levels.has(task.key));
  }

  const lanes: Step[][] = [];
  for (const task of tasks) {
    const level = levels.get(task.key);
    if (level !== undefined) (lanes[level] ??= []).push(task);
  }
  return {lanes, blocked: remaining};
}

export function ExecutionHorizon({tasks, events}: {tasks: Step[]; events: Event[]}) {
  const {lanes, blocked} = useMemo(() => getLanes(tasks), [tasks]);
  const running = tasks.filter(task => task.state === "running");
  const titles = new Map(tasks.map(task => [task.key, task.definition.title]));

  function renderTask(task: Step) {
    const history = events.filter(event => event.task_key === task.key);
    return <details key={task.key} className="timeline-record">
      <summary>{task.definition.title} · {task.ready ? "Pronta" : task.state}</summary>
      <p>Dependências · {task.definition.depends_on.map(key => titles.get(key) ?? key).join(", ") || "Nenhuma"}</p>
      {history.length > 0 && <ul>{history.map(record => <li key={record.id}>
        <time dateTime={record.timestamp}>{new Date(record.timestamp).toLocaleString("pt-BR")}</time>
        {" · "}{record.action}
      </li>)}</ul>}
    </details>;
  }

  return <section>
    <h4>Horizonte de Execução</h4>
    <p>Faixas por dependência do plano. Duração estimada indisponível.</p>
    {running.length > 0 && <p>Execução observada · {running.map(task => task.definition.title).join(", ")}</p>}
    <ol>{lanes.map((lane, index) => <li key={index}>
      <strong>Faixa {index + 1}</strong>
      <div className="spectral-metrics">{lane.map(renderTask)}</div>
    </li>)}</ol>
    {blocked.length > 0 && <div role="status">
      <p>Dependências ausentes ou circulares impedem ordenar estas etapas.</p>
      {blocked.map(renderTask)}
    </div>}
  </section>;
}
