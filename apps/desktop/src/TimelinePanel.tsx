import {useState} from "react";

export type TimelineEvent = {
  id: string;
  timestamp: string;
  category: string;
  action: string;
  source: string;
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
};

export function TimelinePanel({events, updates, updateAvailable, error}: {
  events: TimelineEvent[];
  updates: UpdateEvent[];
  updateAvailable: boolean;
  error: string;
}) {
  const [category, setCategory] = useState("");
  const [query, setQuery] = useState("");
  const search = query.trim().toLocaleLowerCase();
  const records = [
    ...events.map(event => ({...event, actor: "", revision: ""})),
    ...updates.map(event => ({
      id: `update:${event.id}`,
      timestamp: event.timestamp,
      category: "update",
      action: event.event,
      source: "Registro de atualizações",
      actor: event.actor === "user" ? "Usuário" : event.actor === "nexus" ? "NEXUS" : "",
      revision: event.head_sha,
    })),
  ].filter(event => {
    if (category && event.category !== category) return false;
    return [categories[event.category], event.action, event.source, event.actor, event.revision]
      .some(value => value?.toLocaleLowerCase().includes(search));
  }).sort((left, right) => Date.parse(right.timestamp) - Date.parse(left.timestamp) || left.id.localeCompare(right.id));

  return <details>
    <summary>Ecos do Tempo · últimos 7 dias</summary>
    <label>Categoria <select value={category} onChange={event => setCategory(event.target.value)}>
      <option value="">Todas</option>
      {Object.entries(categories).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
    </select></label>
    <label>Pesquisar acontecimentos <input type="search" value={query} onChange={event => setQuery(event.target.value)}/></label>
    {!updateAvailable && <p>Registro de atualizações indisponível.</p>}
    {error && <p role="status">{error}</p>}
    <p role="status">{records.length === 1 ? "1 acontecimento" : `${records.length} acontecimentos`}</p>
    {!records.length && !error && <p>Nenhum acontecimento encontrado.</p>}
    {records.map(event => <details className="notice-record" key={event.id}>
      <summary><time dateTime={event.timestamp}>{new Date(event.timestamp).toLocaleString()}</time>
        {" · "}{categories[event.category] ?? event.category}{" · "}{event.action}</summary>
      <dl>
        <dt>Fonte</dt><dd>{event.source}</dd>
        <dt>Responsável</dt><dd>{event.actor || "Não registrado"}</dd>
        {event.revision && <><dt>Revisão</dt><dd><code>{event.revision}</code></dd></>}
      </dl>
    </details>)}
  </details>;
}
