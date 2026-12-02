import { invoke } from "@tauri-apps/api/core";
import { useEffect, useRef, useState } from "react";
import { WorkspaceMemoryLink } from "./WorkspaceMemoryLink";
import { WorkspaceVaultHistory } from "./WorkspaceVaultHistory";
import { useWorkspaceCollection } from "./workspaceCollection";

import { getWorkspaceProject, type ProjectSummary } from "./ProjectsPanel";

type NoteContent = { title: string; markdown: string; projectId?: string; taskKey?: string; decisionId?: string; memoryId?: string; tags?: string };
type Revision = NoteContent & { savedAt: string };
type Note = NoteContent & { id: string; revisions?: Revision[]; archived?: boolean };
const revisionLimit = 3;
const activeNoteLimit = 50;
const archivedNoteLimit = 50;
const maxTagInputLength = 240;
const maxTags = 8;
const maxTagLength = 28;

function splitTags(value: string) {
  return value.split(",").map(tag => tag.trim().normalize("NFC").toLocaleLowerCase()).filter(Boolean);
}
type Decision = { id: string; title: string; rationale: string };

function isDecision(value: unknown): value is Decision {
  if (!value || typeof value !== "object") return false;
  const { id, title, rationale } = value as Partial<Decision>;
  return typeof id === "string" && id.length <= 64 &&
    typeof title === "string" && Boolean(title.trim()) && title.length <= 100 &&
    typeof rationale === "string" && rationale.length <= 2000;
}

function isContent(value: unknown): value is NoteContent {
  if (!value || typeof value !== "object" || !("title" in value) || !("markdown" in value)) return false;
  return typeof value.title === "string" && value.title.trim().length > 0 && value.title.length <= 100 &&
    typeof value.markdown === "string" && value.markdown.length <= 8000 &&
    (!("tags" in value) || (typeof value.tags === "string" && value.tags.length <= maxTagInputLength)) &&
    (!("projectId" in value) || (typeof value.projectId === "string" && value.projectId.length <= 64)) &&
    (!("memoryId" in value) || (typeof value.memoryId === "string" && value.memoryId.length <= 64)) &&
    (!("decisionId" in value) || (typeof value.decisionId === "string" && value.decisionId.length <= 64)) &&
    (!("taskKey" in value) || (typeof value.taskKey === "string" && value.taskKey.length <= 64 &&
      (!value.taskKey || Boolean("projectId" in value && value.projectId))));
}

function isRevision(value: unknown): value is Revision {
  return isContent(value) && "savedAt" in value && typeof value.savedAt === "string" &&
    value.savedAt.length <= 24 && Number.isFinite(Date.parse(value.savedAt));
}

function isNote(value: unknown): value is Note {
  if (!isContent(value) || !("id" in value) || typeof value.id !== "string") return false;
  if ("archived" in value && typeof value.archived !== "boolean") return false;
  if (!("revisions" in value)) return true;
  return Array.isArray(value.revisions) && value.revisions.length <= revisionLimit && value.revisions.every(isRevision);
}

export function WorkspaceNotesPanel({ projects }: { projects: ProjectSummary[] }) {
  const { items, save, refresh, conflict, error, saving, loading, migrationCount, migrate, applyExternal } = useWorkspaceCollection("notes", activeNoteLimit + archivedNoteLimit, isNote);
  const decisions = useWorkspaceCollection("decisions", 50, isDecision);
  const [decision, setDecision] = useState({ title: "", rationale: "" });
  const [vaultPreview, setVaultPreview] = useState<{ note: Note; base: NoteContent; title: string; markdown: string }>();
  const [transferStatus, setTransferStatus] = useState("");
  const [transferBusy, setTransferBusy] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  const [tagFilter, setTagFilter] = useState("");
  const [noteStatus, setNoteStatus] = useState("");
  const [tagError, setTagError] = useState("");
  const [projectFilter, setProjectFilter] = useState<string | null>(null);
  const [draft, setDraft] = useState<Note>({ id: "", title: "", markdown: "" });
  const projectId = draft.projectId ?? "";
  const [taskList, setTaskList] = useState<{
    projectId: string; tasks: { key: string; title: string }[]; failed?: boolean;
  }>();
  const currentTasks = taskList?.projectId === projectId ? taskList : undefined;
  const tasks = currentTasks?.tasks ?? [];

  useEffect(() => {
    if (!projectId) return;
    let active = true;
    setTaskList(undefined);
    void getWorkspaceProject(projectId).then(project => {
      if (!active) return;
      const tasks = project.tasks.map(({ key, definition }) => ({ key, title: definition.title }));
      setTaskList({ projectId, tasks });
    }).catch(() => {
      if (active) setTaskList({ projectId, tasks: [], failed: true });
    });
    return () => { active = false; };
  }, [projectId, projects]);
  const needle = query.trim().toLocaleLowerCase();
  const activeNotes = items.filter(note => !note.archived);
  const archivedNotes = items.filter(note => note.archived);
  const tags = [...new Set(activeNotes.flatMap(note => splitTags(note.tags ?? "")))].sort((a, b) => a.localeCompare(b));
  const activeTag = tags.includes(tagFilter) ? tagFilter : "";
  const visible = activeNotes.filter(note =>
    (projectFilter === null || (note.projectId ?? "") === projectFilter) &&
    (!activeTag || splitTags(note.tags ?? "").includes(activeTag)) &&
    [note.title, note.markdown, note.tags ?? ""].join("\n").toLocaleLowerCase().includes(needle)
  );

  const selected = activeNotes.find(item => item.id === draft.id);

  async function record(content: NoteContent) {
    const title = content.title.trim();
    if (!title) return;
    setNoteStatus("");
    if (!selected && activeNotes.length >= activeNoteLimit) {
      setNoteStatus("O limite de 50 notas ativas foi atingido. Arquive uma nota antes de criar outra.");
      return;
    }
    const projectId = content.projectId ?? "";
    const taskKey = projectId ? content.taskKey ?? "" : "";
    const decisionId = content.decisionId ?? "";
    const memoryId = content.memoryId ?? "";
    const uniqueTags = [...new Set(splitTags(content.tags ?? ""))];
    const tags = uniqueTags.join(", ");
    if (uniqueTags.length > maxTags || uniqueTags.some(tag => tag.length > maxTagLength) || tags.length > maxTagInputLength) {
      setTagError("Use até oito etiquetas, com até 28 caracteres cada.");
      return;
    }
    setTagError("");
    if (selected?.title === title && selected.markdown === content.markdown &&
        (selected.projectId ?? "") === projectId && (selected.taskKey ?? "") === taskKey &&
        (selected.decisionId ?? "") === decisionId && (selected.memoryId ?? "") === memoryId &&
        (selected.tags ?? "") === tags) return;
    const revisions = selected
      ? [{ title: selected.title, markdown: selected.markdown, projectId: selected.projectId ?? "", taskKey: selected.taskKey ?? "", decisionId: selected.decisionId ?? "", memoryId: selected.memoryId ?? "", tags: selected.tags ?? "", savedAt: new Date().toISOString() },
        ...(selected.revisions ?? [])].slice(0, revisionLimit)
      : [];
    const note = { id: selected?.id ?? crypto.randomUUID(), title, markdown: content.markdown, projectId, taskKey, decisionId, memoryId, tags, revisions };
    if (await save(selected ? items.map(item => item.id === selected.id ? note : item) : [note, ...items])) {
      setDraft(current => current === content ? note : current);
    }
  }

  async function updateArchive(note: Note, archived: boolean) {
    setNoteStatus("");
    if (archived && archivedNotes.length >= archivedNoteLimit) {
      setNoteStatus("O arquivo já contém 50 notas.");
      return;
    }
    if (!archived && activeNotes.length >= activeNoteLimit) {
      setNoteStatus("O limite de 50 notas ativas foi atingido. Arquive uma nota antes de restaurar outra.");
      return;
    }
    if (await save(items.map(item => item.id === note.id ? { ...item, archived } : item))) {
      if (archived) setDraft(current => current === note ? { id: "", title: "", markdown: "" } : current);
      setNoteStatus(archived ? "Nota arquivada." : "Nota restaurada.");
    }
  }

  async function importFile(file: File) {
    setTransferStatus("");
    setTransferBusy(true);
    try {
      if (!/\.(md|markdown|txt)$/i.test(file.name) || file.size > 32_512) {
        throw new Error("Selecione um Markdown ou TXT de até 32.512 bytes.");
      }
      const source = new TextDecoder("utf-8", { fatal: true })
        .decode(await file.arrayBuffer()).replace(/\r\n?/g, "\n");
      const heading = /^# ([^\n]+)\n?/.exec(source);
      const title = (heading?.[1] ?? file.name.replace(/\.[^.]+$/, "")).trim().slice(0, 100);
      const markdown = heading ? source.slice(heading[0].length).replace(/^\n/, "") : source;
      if (!title || markdown.length > 8000 || markdown.includes("\0")) {
        throw new Error("A nota precisa de um título e pode ter até 8.000 caracteres de texto.");
      }
      setTagError("");
      setDraft({ id: "", title, markdown, projectId: "" });
      setTransferStatus("Arquivo carregado no editor. Salve para criar uma nova nota.");
    } catch (failure) {
      setTransferStatus(failure instanceof TypeError
        ? "O arquivo precisa estar em UTF-8."
        : failure instanceof Error ? failure.message : "Não foi possível importar o arquivo.");
    } finally {
      setTransferBusy(false);
    }
  }

  async function previewVault(note: Note, base: NoteContent = note) {
    setTransferBusy(true);
    setTransferStatus("");
    setVaultPreview(undefined);
    try {
      const result = await invoke<{ title: string; markdown: string; changed: boolean }>("backend_workspace_preview", {
        id: note.id, title: base.title, markdown: base.markdown, confirmed: true,
      });
      if (result.changed) setVaultPreview({ note, base, title: result.title, markdown: result.markdown });
      else setTransferStatus("O arquivo do vault corresponde à versão consultada.");
    } catch (error) {
      setTransferStatus(String(error).includes("HTTP 404")
        ? "Nenhuma exportação encontrada para a versão consultada."
        : "Não foi possível ler o arquivo. Confira o formato Markdown, o backend e o Guardian.");
    } finally {
      setTransferBusy(false);
    }
  }

  async function exportSaved(note: Note) {
    setTransferBusy(true);
    setTransferStatus("");
    try {
      const result = await invoke<{ filename: string; directory: string }>("backend_workspace_export", {
        id: note.id, title: note.title, markdown: note.markdown, confirmed: true,
      });
      setTransferStatus(`Nota exportada em ${result.directory}/${result.filename}`);
    } catch (error) {
      setTransferStatus(String(error).includes("HTTP 409")
        ? "Já existe uma exportação desta versão no vault. O arquivo anterior foi preservado."
        : "Não foi possível exportar. Confira o backend e o Guardian.");
    } finally {
      setTransferBusy(false);
    }
  }

  return <section inert={saving} aria-busy={saving}>
    <h2>Notas do workspace</h2>
    {loading && <p>Carregando notas do banco local…</p>}
    {migrationCount > 0 && <div>
      <p>Existem {migrationCount} notas antigas no WebView. Importe antes de salvar novas notas. A cópia original será mantida.</p>
      <button disabled={saving || conflict || loading} onClick={() => void migrate()}>Importar notas antigas para SQLite</button>
    </div>}
    {error && !conflict && <button disabled={loading || saving} onClick={() => void refresh()}>Tentar carregar notas novamente</button>}
    <input ref={fileInput} type="file" accept=".md,.markdown,.txt" hidden onChange={event => {
      const file = event.target.files?.[0];
      event.target.value = "";
      if (file) void importFile(file);
    }}/>
    <button disabled={transferBusy} onClick={() => fileInput.current?.click()}>Importar Markdown ou TXT</button>
    <button disabled={!selected || transferBusy} onClick={() => { if (selected) void exportSaved(selected); }}>
      Exportar nota salva para o vault
    </button>
    <button disabled={!selected || draft !== selected || transferBusy} onClick={() => {
      if (selected) void previewVault(selected);
    }}>Revisar alterações do vault</button>
    {vaultPreview && draft === vaultPreview.note && selected === vaultPreview.note && <div>
      {(vaultPreview.base.title !== selected.title || vaultPreview.base.markdown !== selected.markdown) && <>
        <p>A versão local mudou desde a exportação. Compare os textos antes de escolher o que salvar.</p>
        <h3>Versão exportada originalmente</h3>
        <strong>{vaultPreview.base.title}</strong>
        <pre>{vaultPreview.base.markdown}</pre>
        <h3>Versão local atual</h3>
        <strong>{selected.title}</strong>
        <pre>{selected.markdown}</pre>
      </>}
      <h3>Versão do vault</h3>
      <strong>{vaultPreview.title}</strong>
      <pre>{vaultPreview.markdown}</pre>
      <button onClick={() => {
        setDraft({ ...selected, title: vaultPreview.title, markdown: vaultPreview.markdown });
        setVaultPreview(undefined);
        setTransferStatus("Alterações carregadas no editor. Use Salvar nota para confirmá-las.");
      }}>Carregar versão do vault no editor</button>
      <button onClick={() => {
        setDraft({ ...selected, id: "", title: vaultPreview.title, markdown: vaultPreview.markdown, revisions: [] });
        setVaultPreview(undefined);
        setTransferStatus("Cópia carregada no editor. Use Salvar nota para criá-la.");
      }}>Preparar cópia da versão do vault</button>
      <button onClick={() => setVaultPreview(undefined)}>Fechar prévia</button>
    </div>}
    {selected && draft === selected && !conflict && !loading && <WorkspaceVaultHistory
      key={JSON.stringify([selected.id, selected.title, selected.markdown])}
      note={selected} disabled={saving || transferBusy}
      onApply={async (base, externalDigest) => {
        setTransferStatus("");
        const committed = await applyExternal({ id: selected.id, base_digest: base, expected_digest: externalDigest });
        if (!committed) return false;
        const updated = committed.find(note => note.id === selected.id);
        if (updated) setDraft(current => current === selected ? updated : current);
        setVaultPreview(undefined);
        setTransferStatus("Alteração externa aplicada com revisão e backup no SQLite.");
        return true;
      }}
      onReview={(base, external) => {
        setVaultPreview({ note: selected, base, title: external.title, markdown: external.markdown });
        setTransferStatus("Compare as versões antes de salvar. O arquivo externo não será alterado.");
      }}/>}
    {transferStatus && <p role="status">{transferStatus}</p>}
    <label>Buscar notas <input maxLength={100} value={query} onChange={event => setQuery(event.target.value)}/></label>
    <label>Filtrar notas por projeto <select aria-label="Filtrar notas por projeto" value={projectFilter ?? ":all"} onChange={event =>
      setProjectFilter(event.target.value === ":all" ? null : event.target.value)}>
      <option value=":all">Todos os projetos</option>
      <option value="">Sem projeto</option>
      {projectFilter && !projects.some(project => project.id === projectFilter) &&
        <option value={projectFilter}>Projeto indisponível</option>}
      {projects.map(project => <option key={project.id} value={project.id}>{project.objective}</option>)}
    </select></label>
    <label>Filtrar por etiqueta <select value={activeTag} onChange={event => setTagFilter(event.target.value)}>
      <option value="">Todas as etiquetas</option>
      {tags.map(tag => <option key={tag} value={tag}>{tag}</option>)}
    </select></label>
    <ul>{visible.map(note => <li key={note.id}><button onClick={() => { setTagError(""); setDraft(note); }}>{note.title}</button>
      {note.projectId && <> · {projects.find(project => project.id === note.projectId)?.objective ?? "Projeto indisponível"}</>}
      {note.tags && <> · {note.tags}</>}
    </li>)}</ul>
    <button onClick={() => { setTagError(""); setDraft({ id: "", title: "", markdown: "" }); }}>Nova nota</button>
    <label>Título <input maxLength={100} value={draft.title} onChange={event => setDraft({ ...draft, title: event.target.value })}/></label>
    <label>Projeto da nota <select aria-label="Projeto da nota" value={draft.projectId ?? ""} onChange={event => setDraft({ ...draft, projectId: event.target.value, taskKey: "" })}>
      <option value="">Sem projeto</option>
      {draft.projectId && !projects.some(project => project.id === draft.projectId) &&
        <option value={draft.projectId}>Projeto indisponível</option>}
      {projects.map(project => <option key={project.id} value={project.id}>{project.objective}</option>)}
    </select></label>
    {projectId && <>
      <label>Tarefa da nota <select aria-label="Tarefa da nota" value={draft.taskKey ?? ""}
        onChange={event => setDraft({ ...draft, taskKey: event.target.value })}>
        <option value="">Sem tarefa</option>
        {draft.taskKey && !tasks.some(task => task.key === draft.taskKey) &&
          <option value={draft.taskKey}>Tarefa vinculada: {draft.taskKey}</option>}
        {tasks.map(task => <option key={task.key} value={task.key}>{task.title}</option>)}
      </select></label>
      {!currentTasks && <p role="status">Carregando tarefas do projeto…</p>}
      {currentTasks?.failed && <p role="status">Tarefas indisponíveis. Atualize os projetos para tentar novamente.</p>}
    </>}
    <label>Decisão da nota <select value={draft.decisionId ?? ""}
      onChange={event => setDraft({ ...draft, decisionId: event.target.value })}>
      <option value="">Sem decisão</option>
      {draft.decisionId && !decisions.items.some(item => item.id === draft.decisionId) &&
        <option value={draft.decisionId}>Decisão indisponível</option>}
      {decisions.items.map(item => <option key={item.id} value={item.id}>{item.title}</option>)}
    </select></label>
    <WorkspaceMemoryLink key={draft.id} memoryId={draft.memoryId ?? ""}
      onChange={memoryId => setDraft(current => ({ ...current, memoryId }))}/>
    <label>Etiquetas separadas por vírgula <input maxLength={maxTagInputLength} value={draft.tags ?? ""}
      onChange={event => {
        setTagError("");
        setDraft({ ...draft, tags: event.target.value });
      }}/></label>
    {tagError && <p role="alert">{tagError}</p>}
    <label>Texto Markdown <textarea maxLength={8000} value={draft.markdown} onChange={event => setDraft({ ...draft, markdown: event.target.value })}/></label>
    <button disabled={saving || loading || migrationCount > 0 || conflict || !draft.title.trim()} onClick={() => void record(draft)}>Salvar nota</button>
    {selected && <button type="button" disabled={draft !== selected || transferBusy}
      onClick={() => void updateArchive(selected, true)}>Arquivar nota salva</button>}
    {noteStatus && <p role="status">{noteStatus}</p>}
    {archivedNotes.length > 0 && <details>
      <summary>Notas arquivadas ({archivedNotes.length})</summary>
      <ul>{archivedNotes.map(note => <li key={note.id}>
        <details>
          <summary>{note.title}</summary>
          <pre>{note.markdown}</pre>
          <button type="button" onClick={() => void updateArchive(note, false)}>Restaurar nota</button>
        </details>
      </li>)}</ul>
    </details>}
    {selected?.revisions && selected.revisions.length > 0 && <details>
      <summary>Versões anteriores</summary>
      <ol>{selected.revisions.map((revision, index) => <li key={`${revision.savedAt}-${index}`}>
        <strong>{revision.title}</strong> · <time dateTime={revision.savedAt}>{new Date(revision.savedAt).toLocaleString("pt-BR")}</time>
        <pre>{revision.markdown}</pre>
        <button disabled={draft !== selected || transferBusy} onClick={() => void previewVault(selected, revision)}>
          Revisar exportação desta versão no vault
        </button>
        <button onClick={() => setDraft({ ...selected, title: revision.title, markdown: revision.markdown, projectId: revision.projectId ?? "", taskKey: revision.taskKey ?? "", decisionId: revision.decisionId ?? "", memoryId: revision.memoryId ?? "", tags: revision.tags ?? "" })}>
          Usar esta versão no editor
        </button>
      </li>)}</ol>
    </details>}
    <details>
      <summary>Decisões do workspace</summary>
      {decisions.loading && <p>Carregando decisões do banco local…</p>}
      {decisions.migrationCount > 0 && <div>
        <p>Existem {decisions.migrationCount} decisões antigas. A importação preserva a cópia original.</p>
        <button disabled={decisions.saving || decisions.loading || decisions.conflict} onClick={() => void decisions.migrate()}>Importar decisões antigas para SQLite</button>
      </div>}
      {decisions.error && !decisions.conflict && <button disabled={decisions.loading || decisions.saving} onClick={() => void decisions.refresh()}>Tentar carregar decisões novamente</button>}
      <form onSubmit={async event => {
        event.preventDefault();
        const title = decision.title.trim();
        if (!title) return;
        const item = { id: crypto.randomUUID(), title, rationale: decision.rationale.trim() };
        if (await decisions.save([item, ...decisions.items])) {
          setDecision(current => current === decision ? { title: "", rationale: "" } : current);
        }
      }}>
        <label>Título da decisão <input required maxLength={100} value={decision.title}
          onChange={event => setDecision({ ...decision, title: event.target.value })}/></label>
        <label>Motivo da decisão <textarea maxLength={2000} value={decision.rationale}
          onChange={event => setDecision({ ...decision, rationale: event.target.value })}/></label>
        <button disabled={decisions.saving || decisions.loading || decisions.conflict || decisions.migrationCount > 0 || !decision.title.trim()}>Registrar decisão</button>
      </form>
      <ul>{decisions.items.map(item => <li key={item.id}>
        <strong>{item.title}</strong>
        {item.rationale && <p>{item.rationale}</p>}
      </li>)}</ul>
      {decisions.conflict && <button type="button" onClick={() => void decisions.refresh()}>
        Carregar decisões atuais
      </button>}
      {decisions.error && <p role="alert">{decisions.error}</p>}
    </details>
    {conflict && <div>
      <button type="button" disabled={loading || saving} onClick={async () => {
        const current = await refresh();
        if (current) setDraft(current.find(note => note.id === draft.id && !note.archived) ?? { id: "", title: "", markdown: "" });
      }}>Descartar rascunho e carregar notas atuais</button>
      <button type="button" disabled={loading || saving} onClick={async () => {
        if (await refresh()) setDraft({ ...draft, id: "", revisions: [] });
      }}>Manter rascunho como nova nota</button>
    </div>}
    {error && <p role="alert">{error}</p>}
  </section>;
}
