import { useState } from "react";
import { useLocalCollection } from "./localCollection";

type NoteContent = { title: string; markdown: string };
type Revision = NoteContent & { savedAt: string };
type Note = NoteContent & { id: string; revisions?: Revision[] };
const revisionLimit = 3;

function isContent(value: unknown): value is NoteContent {
  if (!value || typeof value !== "object" || !("title" in value) || !("markdown" in value)) return false;
  return typeof value.title === "string" && value.title.trim().length > 0 && value.title.length <= 100 &&
    typeof value.markdown === "string" && value.markdown.length <= 8000;
}

function isRevision(value: unknown): value is Revision {
  return isContent(value) && "savedAt" in value && typeof value.savedAt === "string" &&
    value.savedAt.length <= 24 && Number.isFinite(Date.parse(value.savedAt));
}

function isNote(value: unknown): value is Note {
  if (!isContent(value) || !("id" in value) || typeof value.id !== "string") return false;
  if (!("revisions" in value)) return true;
  return Array.isArray(value.revisions) && value.revisions.length <= revisionLimit && value.revisions.every(isRevision);
}

export function WorkspaceNotesPanel() {
  const { items, save, error } = useLocalCollection("nexus.workspace.notes.v1", 50, isNote);
  const [query, setQuery] = useState("");
  const [draft, setDraft] = useState<Note>({ id: "", title: "", markdown: "" });
  const needle = query.trim().toLocaleLowerCase();
  const visible = items.filter(note => (note.title + "\n" + note.markdown).toLocaleLowerCase().includes(needle));

  const selected = items.find(item => item.id === draft.id);

  function record(content: NoteContent) {
    const title = content.title.trim();
    if (!title) return;
    if (selected?.title === title && selected.markdown === content.markdown) return;
    const revisions = selected
      ? [{ title: selected.title, markdown: selected.markdown, savedAt: new Date().toISOString() },
        ...(selected.revisions ?? [])].slice(0, revisionLimit)
      : [];
    const note = { id: selected?.id ?? crypto.randomUUID(), title, markdown: content.markdown, revisions };
    if (save(selected ? items.map(item => item.id === selected.id ? note : item) : [note, ...items])) setDraft(note);
  }

  return <section>
    <h2>Notas do workspace</h2>
    <label>Buscar notas <input maxLength={100} value={query} onChange={event => setQuery(event.target.value)}/></label>
    <ul>{visible.map(note => <li key={note.id}><button onClick={() => setDraft(note)}>{note.title}</button></li>)}</ul>
    <button onClick={() => setDraft({ id: "", title: "", markdown: "" })}>Nova nota</button>
    <label>Título <input maxLength={100} value={draft.title} onChange={event => setDraft({ ...draft, title: event.target.value })}/></label>
    <label>Texto Markdown <textarea maxLength={8000} value={draft.markdown} onChange={event => setDraft({ ...draft, markdown: event.target.value })}/></label>
    <button disabled={!draft.title.trim()} onClick={() => record(draft)}>Salvar nota</button>
    {selected?.revisions && selected.revisions.length > 0 && <details>
      <summary>Versões anteriores</summary>
      <ol>{selected.revisions.map((revision, index) => <li key={`${revision.savedAt}-${index}`}>
        <strong>{revision.title}</strong> · <time dateTime={revision.savedAt}>{new Date(revision.savedAt).toLocaleString("pt-BR")}</time>
        <pre>{revision.markdown}</pre>
        <button onClick={() => setDraft({ ...selected, title: revision.title, markdown: revision.markdown })}>
          Usar esta versão no editor
        </button>
      </li>)}</ol>
    </details>}
    {error && <p role="alert">{error}</p>}
  </section>;
}
