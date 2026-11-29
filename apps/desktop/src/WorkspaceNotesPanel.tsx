import { useState } from "react";
import { useLocalCollection } from "./localCollection";

type Note = { id: string; title: string; markdown: string };

function isNote(value: unknown): value is Note {
  if (!value || typeof value !== "object" || !("id" in value) || !("title" in value) || !("markdown" in value)) return false;
  return typeof value.id === "string" && typeof value.title === "string" &&
    value.title.trim().length > 0 && value.title.length <= 100 &&
    typeof value.markdown === "string" && value.markdown.length <= 8000;
}

export function WorkspaceNotesPanel() {
  const { items, save, error } = useLocalCollection("nexus.workspace.notes.v1", 50, isNote);
  const [query, setQuery] = useState("");
  const [draft, setDraft] = useState<Note>({ id: "", title: "", markdown: "" });
  const needle = query.trim().toLocaleLowerCase();
  const visible = items.filter(note => (note.title + "\n" + note.markdown).toLocaleLowerCase().includes(needle));

  function record() {
    const note = { ...draft, id: draft.id || crypto.randomUUID(), title: draft.title.trim() };
    if (save(draft.id ? items.map(item => item.id === draft.id ? note : item) : [note, ...items])) setDraft(note);
  }

  return <section>
    <h2>Notas do workspace</h2>
    <label>Buscar notas <input maxLength={100} value={query} onChange={event => setQuery(event.target.value)}/></label>
    <ul>{visible.map(note => <li key={note.id}><button onClick={() => setDraft(note)}>{note.title}</button></li>)}</ul>
    <button onClick={() => setDraft({ id: "", title: "", markdown: "" })}>Nova nota</button>
    <label>Título <input maxLength={100} value={draft.title} onChange={event => setDraft({ ...draft, title: event.target.value })}/></label>
    <label>Texto Markdown <textarea maxLength={8000} value={draft.markdown} onChange={event => setDraft({ ...draft, markdown: event.target.value })}/></label>
    <button disabled={!draft.title.trim()} onClick={record}>Salvar nota</button>
    {error && <p role="alert">{error}</p>}
  </section>;
}
