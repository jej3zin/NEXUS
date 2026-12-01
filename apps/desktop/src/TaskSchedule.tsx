import {useState, type FormEvent} from "react";
import {invoke} from "@tauri-apps/api/core";

const priorities = ["Baixa", "Normal", "Alta", "Urgente"];

function localInput(iso?: string | null) {
  if (!iso) return "";
  const date = new Date(iso);
  if (!Number.isFinite(date.valueOf())) return "";
  return new Date(date.valueOf() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
}

export function TaskSchedule({task, priority, scheduledAt, editable, onChanged}: {
  task: string; priority: number; scheduledAt?: string | null; editable: boolean; onChanged: () => void;
}) {
  const [planned, setPlanned] = useState(() => localInput(scheduledAt));
  const [rank, setRank] = useState(priority);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (saving || !editable) return;
    const date = planned ? new Date(planned) : null;
    if (date && (!Number.isFinite(date.valueOf()) || date.valueOf() <= Date.now())) {
      setError("Escolha uma data futura ou limpe o agendamento.");
      return;
    }
    if (date && !window.confirm("Agendar a execução do plano básico, sujeito aos recursos e permissões no horário escolhido?")) return;
    setSaving(true);
    setError("");
    try {
      await invoke("backend_task_schedule", {task, priority: rank, scheduledAt: date?.toISOString() ?? null});
      onChanged();
    } catch {
      setError("Agendamento indisponível. Confira as permissões, o horário e o estado da tarefa.");
    } finally {
      setSaving(false);
    }
  }

  return <form onSubmit={event => void save(event)}>
    <fieldset disabled={saving || !editable}>
      <legend>Prioridade e agendamento</legend>
      <label>Prioridade <select value={rank} onChange={event => setRank(Number(event.target.value))}>
        {priorities.map((label, value) => <option key={label} value={value}>{label}</option>)}
      </select></label>
      <label>Executar plano básico em <input type="datetime-local" value={planned}
        onChange={event => setPlanned(event.target.value)}/></label>
      <button type="submit" disabled={rank === priority && planned === localInput(scheduledAt)}>
        {saving ? "Salvando…" : "Salvar programação"}
      </button>
    </fieldset>
    {scheduledAt && <p>Horário confirmado · {new Date(scheduledAt).toLocaleString("pt-BR")}</p>}
    {error && <p role="alert">{error}</p>}
  </form>;
}
