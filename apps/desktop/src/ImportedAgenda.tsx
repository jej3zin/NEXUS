import { invoke } from "@tauri-apps/api/core";
import { useState } from "react";

type Reminder = {
  id: string;
  title: string;
  next_run_at: string;
  timezone_name: string;
  paused: number;
  enabled: number;
  priority: number;
};
type Notification = { id: string; title: string; message: string; created_at: string };
type Page<T> = { items: T[]; next: string | null };

export function ImportedAgenda() {
  const [reminders, setReminders] = useState<Page<Reminder> | null>(null);
  const [history, setHistory] = useState<Page<Notification> | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function load(kind: "scheduled_jobs" | "notifications" | "both") {
    setBusy(true);
    setError("");
    try {
      if (kind === "both") {
        const [jobs, notifications] = await Promise.all([
          invoke<Page<Reminder>>("backend_agenda_import", { kind: "scheduled_jobs", after: "" }),
          invoke<Page<Notification>>("backend_agenda_import", { kind: "notifications", after: "" }),
        ]);
        setReminders(jobs);
        setHistory(notifications);
      } else if (kind === "scheduled_jobs" && reminders?.next) {
        const page = await invoke<Page<Reminder>>("backend_agenda_import", { kind, after: reminders.next });
        setReminders({ items: [...reminders.items, ...page.items], next: page.next });
      } else if (kind === "notifications" && history?.next) {
        const page = await invoke<Page<Notification>>("backend_agenda_import", { kind, after: history.next });
        setHistory({ items: [...history.items, ...page.items], next: page.next });
      }
    } catch {
      setError("Não foi possível carregar a agenda importada.");
    } finally {
      setBusy(false);
    }
  }

  return <div>
    <h3>Agenda importada</h3>
    <p>Os registros importados ficam disponíveis para consulta. Os lembretes ainda não são disparados pelo Foundation.</p>
    <button type="button" disabled={busy} onClick={() => void load("both")}>
      {reminders ? "Atualizar agenda importada" : "Carregar agenda importada"}
    </button>
    {error && <p role="alert">{error}</p>}
    {reminders && <>
      <h4>Lembretes</h4>
      {reminders.items.length === 0 && <p>Nenhum lembrete importado.</p>}
      <ul>{reminders.items.map(item => <li key={item.id}>
        {item.title} · {item.next_run_at} · {item.timezone_name} · Prioridade {item.priority}
        {" · "}{item.paused ? "Pausado no legado" : item.enabled ? "Ativo no legado" : "Encerrado no legado"}
      </li>)}</ul>
      {reminders.next && <button type="button" disabled={busy} onClick={() => void load("scheduled_jobs")}>Mais lembretes</button>}
    </>}
    {history && <>
      <h4>Histórico de notificações</h4>
      {history.items.length === 0 && <p>Nenhuma notificação importada.</p>}
      <ul>{history.items.map(item => <li key={item.id}>{item.created_at} · {item.title} {item.message}</li>)}</ul>
      {history.next && <button type="button" disabled={busy} onClick={() => void load("notifications")}>Mais notificações</button>}
    </>}
  </div>;
}
