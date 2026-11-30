import { useState } from "react";
import { ImportedAgenda } from "./ImportedAgenda";
import { useLocalCollection } from "./localCollection";

type AgendaItem = { id: string; title: string; date: string; timezone: string };

function isAgendaItem(value: unknown): value is AgendaItem {
  if (!value || typeof value !== "object" || !("id" in value) || !("title" in value) || !("date" in value) || !("timezone" in value)) return false;
  return typeof value.id === "string" && typeof value.title === "string" &&
    value.title.trim().length > 0 && value.title.length <= 100 &&
    typeof value.date === "string" && /^\d{4}-\d{2}-\d{2}$/.test(value.date) &&
    typeof value.timezone === "string" && value.timezone.length <= 100;
}

function validTimezone(value: string) {
  try {
    new Intl.DateTimeFormat(undefined, { timeZone: value });
    return /^[a-zA-Z][a-zA-Z0-9_+/-]*$/.test(value);
  } catch {
    return false;
  }
}

export function AgendaPanel() {
  const { items, save, error } = useLocalCollection("nexus.agenda.v1", 100, isAgendaItem);
  const [title, setTitle] = useState("");
  const [date, setDate] = useState("");
  const [timezone, setTimezone] = useState(() => Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC");
  const eventTimezone = timezone.trim();
  const timezoneValid = validTimezone(eventTimezone);
  const sorted = [...items].sort((left, right) => left.date.localeCompare(right.date));

  return <section>
    <h2>Agenda local</h2>
    <p>Eventos de dia inteiro</p>
    <form onSubmit={event => {
      event.preventDefault();
      if (!title.trim() || !date || !timezoneValid) return;
      if (save([...items, { id: crypto.randomUUID(), title: title.trim(), date, timezone: eventTimezone }])) {
        setTitle("");
        setDate("");
      }
    }}>
      <label>Evento <input maxLength={100} required value={title} onChange={event => setTitle(event.target.value)}/></label>
      <label>Data <input type="date" required min="2000-01-01" max="2099-12-31" value={date} onChange={event => setDate(event.target.value)}/></label>
      <label>Fuso horário <input required maxLength={100} value={timezone} aria-invalid={!timezoneValid} aria-describedby="agenda-timezone" onChange={event => setTimezone(event.target.value)}/></label>
      <span id="agenda-timezone">{timezoneValid ? "Use um identificador IANA, como America/Sao_Paulo." : "Informe um fuso horário IANA válido."}</span>
      <button disabled={!title.trim() || !date || !timezoneValid}>Adicionar evento</button>
    </form>
    {error && <p role="alert">{error}</p>}
    <ul>{sorted.map(item => <li key={item.id}><time dateTime={item.date}>{item.date}</time> · {item.title} · {item.timezone}
      <button aria-label={`Remover evento ${item.title}`} onClick={() => save(items.filter(event => event.id !== item.id))}>Remover</button>
    </li>)}</ul>
    <ImportedAgenda />
  </section>;
}
