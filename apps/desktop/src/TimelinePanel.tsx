import {useState} from "react";

export type TimelineEvent = {
  id: string;
  timestamp: string;
  category: string;
  action: string;
  source: string;
  group?: string | null;
};

export type TimelineContext = Pick<TimelineEvent, "id" | "category" | "source" | "group"> & {
  revision: string;
};

type UpdateEvent = {id: number; timestamp: string; actor: string; event: string; head_sha: string};

const categories: Record<string, string> = {
  update: "Evolução e atualizações",
  memory: "Memórias",
  learning: "Aprendizado",
  "learning-review": "Revisão de aprendizado",
  project: "Projetos",
  skill: "Habilidades",
  research: "Pesquisa",
  guardian: "Segurança e autorizações",
  task: "Tarefas",
};

const milestones = [
  ["2026-11-24", "Nascimento conceitual documentado"],
  ["2026-11-27", "Início da Foundation v0.1.0"],
  ["2026-11-29", "Foundation definida como versão oficial"],
];

function localDay(date: Date) {
  return `${date.getFullYear()}-${date.getMonth() + 1}-${date.getDate()}`;
}

export function timelineStart(today = new Date()) {
  return new Date(today.getFullYear(), today.getMonth(), today.getDate() - 6).toISOString();
}

export function TimelinePanel({events, updates, updateAvailable, error, expanded = false, onContext}: {
  events: TimelineEvent[];
  updates: UpdateEvent[];
  updateAvailable: boolean;
  error: string;
  expanded?: boolean;
  onContext?: (event: TimelineContext) => void;
}) {
  const [category, setCategory] = useState("");
  const [query, setQuery] = useState("");
  const [day, setDay] = useState("");
  const [actor, setActor] = useState("");
  const [investigated, setInvestigated] = useState("");
  const today = new Date();
  const days = Array.from({length: 7}, (_, offset) =>
    new Date(today.getFullYear(), today.getMonth(), today.getDate() - offset));
  const dayKeys = new Set(days.map(localDay));
  const selectedDay = dayKeys.has(day) ? day : "";
  const search = query.trim().toLocaleLowerCase();
  const candidates = [
    ...events.map(event => ({...event, actor: "", revision: ""})),
    ...updates.map(event => ({
      id: `update:${event.id}`,
      timestamp: event.timestamp,
      category: "update",
      action: event.event,
      source: "Registro de atualizações",
      actor: event.actor === "user" ? "Usuário" : event.actor === "nexus" ? "NEXUS" : "",
      revision: event.head_sha,
      group: `update:${event.head_sha}`,
    })),
  ].sort((left, right) => Date.parse(right.timestamp) - Date.parse(left.timestamp) || left.id.localeCompare(right.id));
  const records = candidates.filter(event => {
    const eventDay = localDay(new Date(event.timestamp));
    if (!dayKeys.has(eventDay) || (selectedDay && selectedDay !== eventDay)) return false;
    if (actor && event.actor !== actor) return false;
    if (category && event.category !== category) return false;
    return [categories[event.category], event.action, event.source, event.actor, event.revision]
      .some(value => value?.toLocaleLowerCase().includes(search));
  });

  const selectedEvent = candidates.find(event => event.id === investigated);
  const group = selectedEvent?.group;
  const sequence = group ? candidates.filter(event => event.group === group) : records;
  const selectedIndex = sequence.findIndex(event => event.id === investigated);

  return <details open={expanded || undefined}>
    <summary>Ecos do Tempo · últimos 7 dias</summary>
    <div className="timeline-toolbar" role="group" aria-label="Dias da timeline">
      <button type="button" aria-pressed={!selectedDay} onClick={() => setDay("")}>Todos os dias</button>
      {days.map(date => <button key={localDay(date)} type="button"
        aria-pressed={selectedDay === localDay(date)} onClick={() => setDay(localDay(date))}>
        {date.toLocaleDateString("pt-BR", {day: "numeric", month: "short"})}
      </button>)}
    </div>
    <div className="timeline-toolbar">
    <label>Responsável <select value={actor} onChange={event => setActor(event.target.value)}>
      <option value="">Todos</option><option>Usuário</option><option>NEXUS</option>
    </select></label>
    <label>Categoria <select value={category} onChange={event => setCategory(event.target.value)}>
      <option value="">Todas</option>
      {Object.entries(categories).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
    </select></label>
    <label>Pesquisar acontecimentos <input type="search" value={query} onChange={event => setQuery(event.target.value)}/></label>
    </div>
    {!updateAvailable && <p>Registro de atualizações indisponível.</p>}
    {error && <p role="status">{error}</p>}
    <p role="status">{records.length === 1 ? "1 acontecimento" : `${records.length} acontecimentos`}</p>
    {!records.length && !error && <p>Nenhum acontecimento encontrado.</p>}
    {records.map(event => <details className="timeline-record" data-category={event.category} key={event.id}>
      <summary><time dateTime={event.timestamp}>{new Date(event.timestamp).toLocaleString()}</time>
        {" · "}{categories[event.category] ?? event.category}{" · "}{event.action}</summary>
      <dl>
        <dt>Fonte</dt><dd>{event.source}</dd>
        <dt>Responsável</dt><dd>{event.actor || "Não registrado"}</dd>
        {event.revision && <><dt>Revisão</dt><dd><code>{event.revision}</code></dd></>}
      </dl>
      <button type="button" onClick={() => setInvestigated(event.id)}>Investigar acontecimento</button>
      {onContext && ["memory", "learning", "learning-review", "project", "task", "guardian", "update"].includes(event.category) &&
        <button type="button" onClick={() => onContext(event)}>Abrir painel relacionado</button>}
    </details>)}
    {selectedEvent && <section className="timeline-record" aria-label="Ressonância Temporal">
      <h3>Ressonância Temporal</h3>
      <p><time dateTime={selectedEvent.timestamp}>{new Date(selectedEvent.timestamp).toLocaleString()}</time>
        {" · "}{selectedEvent.action}{" · "}{selectedEvent.actor || "Responsável não registrado"}</p>
      {group && sequence.length > 1 ? <>
        <p>Registros com a mesma referência. A lista mostra a ordem dos acontecimentos.</p>
        <ul>{sequence.map(event => <li key={event.id}>
          <button type="button" aria-pressed={event.id === investigated} onClick={() => setInvestigated(event.id)}>
            {new Date(event.timestamp).toLocaleString("pt-BR")} · {event.action}
          </button>
        </li>)}</ul>
      </> : <p>O registro disponível não contém outros acontecimentos com a mesma referência.</p>}
      <div className="timeline-toolbar" role="group" aria-label="Navegação cronológica">
        <button type="button" disabled={selectedIndex < 0 || selectedIndex >= sequence.length - 1}
          onClick={() => setInvestigated(sequence[selectedIndex + 1].id)}>Acontecimento mais antigo</button>
        <button type="button" disabled={selectedIndex <= 0}
          onClick={() => setInvestigated(sequence[selectedIndex - 1].id)}>Acontecimento mais recente</button>
        <button type="button" onClick={() => setInvestigated("")}>Fechar investigação</button>
      </div>
    </section>}
    <details><summary>Marcos Históricos</summary>
      <ul>{milestones.map(([date, label]) => <li key={date}><time dateTime={date}>
        {date.split("-").reverse().join("/")}
      </time> · {label}</li>)}</ul>
      <a href="https://chatgpt.com/space/page_25b6816b4a1c8191822854596d11a258">Consultar registro de referência</a>
    </details>
  </details>;
}
