import { ImportedAgenda } from "./ImportedAgenda";
import { useEffect, useRef, useState } from "react";
import { DailyJournalPanel } from "./DailyJournalPanel";
import { AgendaSessionReminders, type useAgendaReminders } from "./AgendaSessionReminders";
import { agendaCalendar, eventCalendarUid, readAgendaCalendar } from "./agendaCalendar";
import { getWorkspaceProject, listWorkspaceProjects, type ProjectSummary } from "./ProjectsPanel";
import { useWorkspaceCollection } from "./workspaceCollection";

const firstDate = "2000-01-01";
const lastDate = "2099-12-31";
const maxOccurrences = 52;
type Recurrence = "once" | "daily" | "weekly";
type AgendaItem = {
  id: string;
  title: string;
  date: string;
  timezone: string;
  projectId?: string;
  taskKey?: string;
  intention?: string;
  origin?: "local_user" | "calendar_import" | "unspecified";
  state?: "open" | "completed" | "cancelled";
  dependencies?: string[];
  calendarUid?: string;
  reminder?: boolean;
  notify?: boolean;
  priority?: "high" | "normal" | "low";
  acknowledged?: string[];
  repeat?: { frequency: "daily" | "weekly"; count: number };
};

function validDate(value: string) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value) || value < firstDate || value > lastDate) return false;
  const date = new Date(value);
  return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value;
}

function occurrenceDate(start: string, index: number, frequency: "daily" | "weekly") {
  const date = new Date(start);
  date.setUTCDate(date.getUTCDate() + index * (frequency === "weekly" ? 7 : 1));
  return date.toISOString().slice(0, 10);
}

function isAgendaItem(value: unknown): value is AgendaItem {
  if (!value || typeof value !== "object" || !("id" in value) || !("title" in value) || !("date" in value) || !("timezone" in value)) return false;
  if (!(typeof value.id === "string" && typeof value.title === "string" &&
    value.title.trim().length > 0 && value.title.length <= 100 &&
    typeof value.date === "string" && validDate(value.date) &&
    typeof value.timezone === "string" && value.timezone.length <= 100)) return false;
  if ("projectId" in value && (typeof value.projectId !== "string" || value.projectId.length > 64)) return false;
  if ("taskKey" in value && (typeof value.taskKey !== "string" || !value.taskKey ||
      value.taskKey.length > 64 || !("projectId" in value && value.projectId))) return false;
  if ("calendarUid" in value && (typeof value.calendarUid !== "string" ||
      !value.calendarUid || value.calendarUid.length > 255 || /[\x00-\x1f\x7f]/.test(value.calendarUid))) return false;
  if ("intention" in value && (typeof value.intention !== "string" || value.intention.length > 500)) return false;
  if ("origin" in value && !["local_user", "calendar_import", "unspecified"].includes(String(value.origin))) return false;
  if ("state" in value && !["open", "completed", "cancelled"].includes(String(value.state))) return false;
  if ("dependencies" in value && (!Array.isArray(value.dependencies) || value.dependencies.length > 4 ||
      !value.dependencies.every(id => typeof id === "string" && id && id.length <= 64 && id !== value.id) ||
      new Set(value.dependencies).size !== value.dependencies.length)) return false;
  if ("priority" in value && !["high","normal","low"].some(item => item === value.priority)) return false;
  if ("notify" in value && typeof value.notify !== "boolean") return false;
  if ("reminder" in value && typeof value.reminder !== "boolean") return false;
  if ("acknowledged" in value && (!Array.isArray(value.acknowledged) ||
      value.acknowledged.length > maxOccurrences ||
      !value.acknowledged.every(date => typeof date === "string" && validDate(date)))) return false;
  if (!("repeat" in value)) return true;
  const repeat = value.repeat;
  return !!repeat && typeof repeat === "object" && "frequency" in repeat && "count" in repeat &&
    (repeat.frequency === "daily" || repeat.frequency === "weekly") &&
    typeof repeat.count === "number" && Number.isInteger(repeat.count) &&
    repeat.count >= 2 && repeat.count <= maxOccurrences &&
    occurrenceDate(value.date, repeat.count - 1, repeat.frequency) <= lastDate;
}

function validTimezone(value: string) {
  try {
    new Intl.DateTimeFormat(undefined, { timeZone: value });
    return /^[a-zA-Z][a-zA-Z0-9_+/-]*$/.test(value);
  } catch {
    return false;
  }
}

function occursOn(item: AgendaItem, date: string) {
  if (!item.repeat) return date === item.date;
  const days = (Date.parse(date) - Date.parse(item.date)) / 86_400_000;
  const interval = item.repeat.frequency === "weekly" ? 7 : 1;
  return days >= 0 && days % interval === 0 && days / interval < item.repeat.count;
}

function reminderDate(item: AgendaItem, now: Date) {
  if (!item.reminder) return null;
  let parts: Intl.DateTimeFormatPart[];
  try {
    parts = new Intl.DateTimeFormat("en", {
      timeZone: item.timezone, year: "numeric", month: "2-digit", day: "2-digit",
    }).formatToParts(now);
  } catch {
    return null;
  }
  const part = (type: string) => parts.find(value => value.type === type)?.value;
  const today = `${part("year")}-${part("month")}-${part("day")}`;
  if (item.acknowledged?.includes(today)) return null;
  return occursOn(item, today) ? today : null;
}

export function AgendaPanel({ visible, remindersControl }: { visible: boolean; remindersControl: ReturnType<typeof useAgendaReminders> }) {
  const {items, save, refresh, conflict, error, saving, loading, migrate, migrationCount} =
    useWorkspaceCollection("agenda", 100, isAgendaItem);
  const unavailable = saving || loading || conflict || migrationCount > 0;
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [projectLoadFailed, setProjectLoadFailed] = useState(false);
  const [projectId, setProjectId] = useState("");
  const [taskKey, setTaskKey] = useState("");
  const [taskList, setTaskList] = useState<{
    projectId: string;
    tasks: { key: string; title: string }[];
    failed?: boolean;
  }>();
  const currentTasks = taskList?.projectId === projectId ? taskList : undefined;
  const tasks = currentTasks?.tasks ?? [];
  useEffect(() => {
    if (!visible || !projectId) return;
    let active = true;
    setTaskList(undefined);
    void getWorkspaceProject(projectId).then(project => {
      if (!active) return;
      setTaskList({
        projectId, tasks: project.tasks.map(({ key, definition }) => ({ key, title: [definition.title, definition.kind === "agent" ? String(definition.arguments.role ?? "") : "", definition.depends_on.length ? `depende de ${definition.depends_on.join(", ")}` : ""].filter(Boolean).join(" · ") })),
      });
    }).catch(() => {
      if (active) setTaskList({ projectId, tasks: [], failed: true });
    });
    return () => { active = false; };
  }, [visible, projectId]);
  const [projectFilter, setProjectFilter] = useState(":all");
  useEffect(() => {
    if (!visible) return;
    let active = true;
    setProjectLoadFailed(false);
    void listWorkspaceProjects().then(projects => {
      if (active) setProjects(projects);
    }).catch(() => {
      if (active) setProjectLoadFailed(true);
    });
    return () => { active = false; };
  }, [visible]);
  const [editingId, setEditingId] = useState("");
  const [formStatus, setFormStatus] = useState("");
  const calendarInput = useRef<HTMLInputElement>(null);
  const [importBusy, setImportBusy] = useState(false);
  const [importStatus, setImportStatus] = useState("");
  const [pendingImport, setPendingImport] = useState<AgendaItem[]>([]);
  const titleInput = useRef<HTMLInputElement>(null);
  const [title, setTitle] = useState("");
  const [date, setDate] = useState("");
  const [timezone, setTimezone] = useState(() => Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC");
  const [frequency, setFrequency] = useState<Recurrence>("once");
  const [notification, setNotification] = useState(false);
  const [priority, setPriority] = useState<NonNullable<AgendaItem["priority"]>>("normal");
  const [intention, setIntention] = useState("");
  const [dependencies, setDependencies] = useState<string[]>([]);
  const [commitmentState, setCommitmentState] = useState<NonNullable<AgendaItem["state"]>>("open");
  const [reminder, setReminder] = useState(false);
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    if (!visible) return;
    const update = () => setNow(new Date());
    update();
    const timer = window.setInterval(update, 30_000);
    window.addEventListener("focus", update);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener("focus", update);
    };
  }, [visible]);
  const [count, setCount] = useState("2");
  const eventTimezone = timezone.trim();
  const timezoneValid = validTimezone(eventTimezone);
  const rank = { high: 0, normal: 1, low: 2 };
  const sorted = [...items].sort((left, right) => left.date.localeCompare(right.date)
    || rank[left.priority ?? "normal"] - rank[right.priority ?? "normal"]);

  const projectNames = new Map(projects.map(project => [project.id, project.objective]));
  const projectOptions = new Map(projectNames);
  for (const item of items) {
    if (item.projectId && !projectOptions.has(item.projectId)) {
      projectOptions.set(item.projectId, `Projeto indisponível (${item.projectId})`);
    }
  }
  const filteredEvents = sorted.filter(item =>
    projectFilter === ":all" || (item.projectId ?? "") === projectFilter);
  const byId = new Map(items.map(item => [item.id, item]));
  const completed = new Set(items.filter(item => item.state === "completed").map(item => item.id));
  function canDependOn(candidate: string, selected: string) {
    if (!selected) return true;
    const queue = [candidate];
    const seen = new Set<string>();
    while (queue.length) {
      const id = queue.pop()!;
      if (id === selected) return false;
      if (seen.has(id)) continue;
      seen.add(id);
      queue.push(...(byId.get(id)?.dependencies ?? []));
    }
    return true;
  }
  const reminders = visible ? sorted.flatMap(item => {
    if ((item.state ?? "open") !== "open" || item.dependencies?.some(id => !completed.has(id))) return [];
    const date = reminderDate(item, now);
    return date ? [{ item, date }] : [];
  }) : [];

  function updateEvent(item: AgendaItem) {
    return save(items.map(event => event.id === item.id ? item : event));
  }

  function resetForm() {
    setEditingId("");
    setProjectId("");
    setTaskKey("");
    setTitle("");
    setDate("");
    setFrequency("once");
    setCount("2");
    setReminder(false);
    setNotification(false);
    setPriority("normal");
    setIntention("");
    setDependencies([]);
    setCommitmentState("open");
  }

  function editEvent(item: AgendaItem) {
    setFormStatus("");
    setEditingId(item.id);
    setProjectId(item.projectId ?? "");
    setTaskKey(item.taskKey ?? "");
    setTitle(item.title);
    setDate(item.date);
    setTimezone(item.timezone);
    setFrequency(item.repeat?.frequency ?? "once");
    setCount(String(item.repeat?.count ?? 2));
    setReminder(Boolean(item.reminder));
    setNotification(Boolean(item.notify));
    setPriority(item.priority ?? "normal");
    setIntention(item.intention ?? "");
    setDependencies(item.dependencies ?? []);
    setCommitmentState(item.state ?? "open");
    titleInput.current?.focus();
  }

  async function submitEvent() {
    if (!title.trim() || !validDate(date) || !timezoneValid) return;
    setFormStatus("");
    const existing = items.find(item => item.id === editingId);
    if (editingId && !existing) return;
    const item: AgendaItem = {
      id: existing?.id ?? crypto.randomUUID(), title: title.trim(), date, timezone: eventTimezone, priority,
      reminder: commitmentState === "open" && reminder, notify: commitmentState === "open" && reminder && notification,
      origin: existing ? existing.origin ?? "unspecified" : "local_user",
      intention: intention.trim(), dependencies, state: commitmentState,
    };
    if (commitmentState === "completed" && dependencies.some(id => !completed.has(id))) {
      setFormStatus("Conclua os compromissos vinculados antes de finalizar este.");
      return;
    }
    if (existing?.state === "completed" && commitmentState !== "completed" &&
        items.some(event => event.state === "completed" && event.dependencies?.includes(existing.id))) {
      setFormStatus("Reabra primeiro os compromissos concluídos que dependem deste.");
      return;
    }
    if (projectId) {
      item.projectId = projectId;
      if (taskKey) item.taskKey = taskKey;
    }
    if (existing?.calendarUid) item.calendarUid = existing.calendarUid;
    if (frequency !== "once") item.repeat = { frequency, count: Number(count) };
    if (!isAgendaItem(item)) {
      setFormStatus("Escolha entre 2 e 52 ocorrências, com todas as datas até 31/12/2099.");
      return;
    }
    if (existing?.acknowledged && existing.timezone === item.timezone) {
      item.acknowledged = existing.acknowledged.filter(day => occursOn(item, day));
    }
    const saved = existing ? await updateEvent(item) : await save([...items, item]);
    if (saved) {
      resetForm();
      setFormStatus(existing ? "Alterações salvas." : "Evento adicionado.");
    }
  }

  async function loadCurrentAgenda() {
    const current = await refresh();
    if (current && editingId) {
      resetForm();
      setFormStatus("Agenda atualizada. Selecione o evento novamente para editar.");
    }
  }

  async function previewImport(file: File) {
    setImportBusy(true);
    setImportStatus("");
    setPendingImport([]);
    try {
      if (!/\.ics$/i.test(file.name) || file.size > 131_072) throw new Error("Escolha um arquivo .ics de até 128 KiB.");
      const source = new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer());
      const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
      const events = readAgendaCalendar(source).map(event => ({
        ...event, timezone, origin: "calendar_import" as const, id: crypto.randomUUID(),
      }));
      if (!events.every(isAgendaItem)) throw new Error("O arquivo excede os limites de título, data ou recorrência da Agenda.");
      setPendingImport(events);
    } catch (failure) {
      setImportStatus(failure instanceof TypeError ? "O arquivo precisa estar em UTF-8."
        : failure instanceof Error ? failure.message : "Não foi possível ler o calendário.");
    } finally {
      setImportBusy(false);
    }
  }

  const knownUids = new Set(items.map(eventCalendarUid));
  const importable = pendingImport.filter(event => {
    const uid = eventCalendarUid(event);
    if (knownUids.has(uid)) return false;
    knownUids.add(uid);
    return true;
  });

  async function importCalendar() {
    if (!importable.length || items.length + importable.length > 100) return;
    if (await save([...items, ...importable])) {
      setImportStatus(`Eventos importados: ${importable.length}.`);
      setPendingImport([]);
    }
  }

  const scheduled = sorted.filter(event => (event.state ?? "open") === "open");
  function downloadCalendar() {
    const calendar = new Blob([agendaCalendar(scheduled, new Date())], { type: "text/calendar;charset=utf-8" });
    const url = URL.createObjectURL(calendar);
    const link = document.createElement("a");
    link.href = url;
    link.download = "nexus-agenda.ics";
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 30_000);
  }

  return <section aria-busy={saving}>
    <h2>Agenda local</h2>
    <p>Eventos de dia inteiro</p>
    <AgendaSessionReminders events={items} controls={remindersControl}/>
    {visible && <ImportedAgenda/>}
    <DailyJournalPanel/>
    {loading && <p role="status">Carregando a Agenda…</p>}
    {migrationCount > 0 && <div><p>{migrationCount} eventos encontrados nesta janela.</p>
      <button disabled={saving || loading || conflict} onClick={() => void migrate()}>Importar eventos para SQLite</button>
    </div>}
    <button type="button" disabled={saving || !scheduled.length} onClick={downloadCalendar}>Exportar eventos abertos (.ics)</button>
    <input ref={calendarInput} type="file" accept=".ics,text/calendar" hidden onChange={event => {
      const file = event.target.files?.[0];
      event.target.value = "";
      if (file) void previewImport(file);
    }}/>
    <button type="button" disabled={saving || importBusy} onClick={() => calendarInput.current?.click()}>
      Importar calendário (.ics)
    </button>
    {importStatus && <p role="status">{importStatus}</p>}
    {pendingImport.length > 0 && <div>
      <h3>Prévia da importação</h3>
      <p>Novos eventos: {importable.length}. Identificadores repetidos: {pendingImport.length - importable.length}.</p>
      {items.length + importable.length > 100 && <p role="alert">O total excede o limite de 100 eventos.</p>}
      <ul>{importable.map(event => <li key={event.id}>{event.title} · <time dateTime={event.date}>{event.date}</time>
        {event.repeat && ` · ${event.repeat.count} ocorrências ${event.repeat.frequency === "daily" ? "diárias" : "semanais"}`}
      </li>)}</ul>
      <button type="button" disabled={unavailable || !importable.length || items.length + importable.length > 100}
        onClick={() => void importCalendar()}>Confirmar importação</button>
      <button type="button" disabled={saving} onClick={() => setPendingImport([])}>Cancelar importação</button>
    </div>}
    {reminders.length > 0 && <div>
      <h3>Lembretes de hoje</h3>
      <ul>{reminders.map(({ item, date }) => <li key={item.id}>
        {item.title} · <time dateTime={date}>{date}</time> · {item.timezone}{" "}
        <button disabled={saving} aria-label={`Marcar lembrete de ${item.title} como visto`}
          onClick={() => {
            if (reminderDate(item, new Date()) === date) {
              void updateEvent({ ...item, acknowledged: [...(item.acknowledged ?? []), date] });
            } else {
              setNow(new Date());
            }
          }}>Marcar como visto</button>
      </li>)}</ul>
    </div>}
    <form inert={unavailable} onSubmit={event => { event.preventDefault(); void submitEvent(); }}>
      <label>Evento <input ref={titleInput} maxLength={100} required value={title} onChange={event => setTitle(event.target.value)}/></label>
      <label>Data <input type="date" required min={firstDate} max={lastDate} value={date} onChange={event => setDate(event.target.value)}/></label>
      <label>Fuso horário <input required maxLength={100} value={timezone} aria-invalid={!timezoneValid} aria-describedby="agenda-timezone" onChange={event => setTimezone(event.target.value)}/></label>
      <span id="agenda-timezone">{timezoneValid ? "Use um identificador IANA, como America/Sao_Paulo." : "Informe um fuso horário IANA válido."}</span>
      <label>Projeto do evento <select value={projectId} onChange={event => {
        setProjectId(event.target.value);
        setTaskKey("");
      }}>
        <option value="">Sem projeto</option>
        {projectId && !projectNames.has(projectId) &&
          <option value={projectId}>{projectOptions.get(projectId) ?? "Projeto indisponível"}</option>}
        {projects.map(project => <option key={project.id} value={project.id}>{project.objective}</option>)}
      </select></label>
      {projectId && <>
        <label>Tarefa do evento <select value={taskKey} onChange={event => setTaskKey(event.target.value)}>
          <option value="">Sem tarefa</option>
          {taskKey && !tasks.some(task => task.key === taskKey) &&
            <option value={taskKey}>Tarefa vinculada ({taskKey})</option>}
          {tasks.map(task => <option key={task.key} value={task.key}>{task.title}</option>)}
        </select></label>
        {!currentTasks && <p role="status">Carregando tarefas do projeto…</p>}
        {currentTasks?.failed && <p role="status">Tarefas indisponíveis. O vínculo salvo pode ser mantido ou removido.</p>}
      </>}
      {projectLoadFailed && <p role="status">Lista de projetos indisponível. Os vínculos salvos continuam na Agenda.</p>}
      <label>Intenção <textarea maxLength={500} value={intention} onChange={e => setIntention(e.target.value)}/></label>
      <label>Compromissos que precisam terminar primeiro <select value="" disabled={dependencies.length >= 4}
        onChange={e => setDependencies([...dependencies, e.target.value])}>
        <option value="">Vincular compromisso</option>
        {sorted.filter(event => !dependencies.includes(event.id) && canDependOn(event.id, editingId))
          .map(event => <option key={event.id} value={event.id}>{event.title}</option>)}
      </select></label>
      <ul>{dependencies.map(id => <li key={id}>{byId.get(id)?.title ?? id}{" "}
        <button type="button" onClick={() => setDependencies(dependencies.filter(other => other !== id))}>Desvincular</button>
      </li>)}</ul>
      <label>Estado do compromisso <select value={commitmentState} onChange={e => {
        setCommitmentState(e.target.value as typeof commitmentState);
        if (e.target.value !== "open") { setReminder(false); setNotification(false); }
      }}><option value="open">Aberto</option><option value="completed">Concluído</option><option value="cancelled">Cancelado</option></select></label>
      <label>Prioridade <select value={priority} onChange={event => setPriority(event.target.value as typeof priority)}>
        <option value="high">Alta</option><option value="normal">Normal</option><option value="low">Baixa</option>
      </select></label>
      <label>Repetição <select value={frequency} onChange={event => setFrequency(event.target.value as Recurrence)}>
        <option value="once">Uma vez</option>
        <option value="daily">Diária</option>
        <option value="weekly">Semanal</option>
      </select></label>
      {frequency !== "once" && <label>Total de ocorrências <input type="number" required min={2} max={maxOccurrences}
        value={count} onChange={event => setCount(event.target.value)}/></label>}
      <label><input type="checkbox" disabled={commitmentState !== "open"} checked={reminder}
        onChange={event => setReminder(event.target.checked)}/> Lembrar na Agenda no dia do evento</label>
      <label><input type="checkbox" checked={notification} disabled={!reminder || commitmentState !== "open"}
        onChange={event => setNotification(event.target.checked)}/> Avisar também na central enquanto o NEXUS estiver aberto</label>
      <button disabled={unavailable || !title.trim() || !date || !timezoneValid}>{editingId ? "Salvar alterações" : "Adicionar evento"}</button>
      {editingId && <button type="button" onClick={() => { resetForm(); setFormStatus(""); }}>Cancelar edição</button>}
    </form>
    {formStatus && <p role="status">{formStatus}</p>}
    {error && <p role="alert">{error}</p>}
    {(conflict || error) && <button disabled={saving || loading} onClick={() => void loadCurrentAgenda()}>
      {editingId ? "Descartar edição e carregar agenda atual" : "Carregar agenda atual"}
    </button>}
    <label>Filtrar eventos por projeto <select value={projectFilter}
      onChange={event => setProjectFilter(event.target.value)}>
      <option value=":all">Todos os projetos</option>
      <option value="">Sem projeto</option>
      {projectFilter && projectFilter !== ":all" && !projectOptions.has(projectFilter) &&
        <option value={projectFilter}>Projeto indisponível</option>}
      {[...projectOptions].map(([id, name]) => <option key={id} value={id}>{name}</option>)}
    </select></label>
    <ul>{filteredEvents.map(item => {
      const repeat = item.repeat;
      return <li key={item.id}>
        <time dateTime={item.date}>{item.date}</time> · {item.title} · {item.timezone}
        {item.state === "completed" && " · Concluído"}{item.state === "cancelled" && " · Cancelado"}
        {item.intention && <p>{item.intention}</p>}
        {item.origin && item.origin !== "unspecified" && <small>{item.origin === "local_user" ? "Registrado pelo usuário local" : "Importado do calendário"}</small>}
        {item.dependencies?.length ? <p>Depende de {item.dependencies.map(id => byId.get(id)?.title ?? id).join(", ")}</p> : null}
        {item.priority && item.priority !== "normal" && <> · Prioridade {item.priority === "high" ? "alta" : "baixa"}</>}
        {item.projectId && <> · {projectOptions.get(item.projectId)}</>}
        {item.taskKey && <> · Tarefa {item.taskKey}</>}
        {repeat && <details>
          <summary>{repeat.count} ocorrências {repeat.frequency === "daily" ? "diárias" : "semanais"}</summary>
          <ol>{Array.from({ length: repeat.count }, (_, index) => {
            const date = occurrenceDate(item.date, index, repeat.frequency);
            return <li key={date}><time dateTime={date}>{date}</time></li>;
          })}</ol>
        </details>}
        <button disabled={saving || Boolean(editingId)} aria-label={`Editar ${item.title}`}
          onClick={() => editEvent(item)}>Editar</button>
        <button disabled={unavailable || editingId === item.id || (item.state ?? "open") !== "open"} aria-label={`${item.reminder ? "Pausar" : "Ativar"} lembretes de ${item.title}`}
          onClick={() => void updateEvent({ ...item, reminder: !item.reminder })}>
          {item.reminder ? "Pausar lembretes" : "Ativar lembretes"}
        </button>
        <button disabled={unavailable || editingId === item.id || items.some(event => event.dependencies?.includes(item.id))} aria-label={`Remover ${item.repeat ? "série" : "evento"} ${item.title}`}
          onClick={() => void save(items.filter(event => event.id !== item.id))}>
          {item.repeat ? "Remover série" : "Remover"}
        </button>
      </li>;
    })}</ul>
  </section>;
}
