import {useEffect, useRef, useState} from "react";
import {invoke} from "@tauri-apps/api/core";

const schedules = {manual: "Manual", daily: "Diária", weekly: "Semanal"};
type Schedule = keyof typeof schedules;
type Snapshot = {name: string; size: number};

export function BackupsPanel({visible}: {visible: boolean}) {
  const [schedule, setSchedule] = useState<Schedule>();
  const [draft, setDraft] = useState<Schedule>();
  const [items, setItems] = useState<Snapshot[]>();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const inProgress = useRef(false);

  async function request(create: boolean, mode?: Schedule) {
    if (inProgress.current) return;
    if (create && !window.confirm("Criar uma cópia privada do banco de dados do NEXUS neste computador?")) return;
    if (mode && !window.confirm(`Ativar programação ${schedules[mode].toLowerCase("pt-BR")} das cópias locais?`)) return;
    inProgress.current = true;
    setBusy(true);
    setMessage("");
    setError("");
    try {
      if (create) {
        const item = await invoke<Snapshot>("backend_backups", {create: true});
        setMessage(`Cópia verificada criada · ${item.name}`);
      }
      if (mode) {
        const saved = await invoke<{schedule: Schedule}>("backend_backups", {create: false, schedule: mode});
        setSchedule(saved.schedule);
        setDraft(undefined);
        setMessage(`Programação ${schedules[saved.schedule].toLowerCase("pt-BR")} confirmada.`);
      }
      const result = await invoke<{items: Snapshot[]; schedule: Schedule}>("backend_backups", {create: false});
      setItems(result.items);
      setSchedule(result.schedule);
    } catch (failure) {
      setError(typeof failure === "string" ? failure : "Cópias locais indisponíveis.");
    } finally {
      inProgress.current = false;
      setBusy(false);
    }
  }

  useEffect(() => {if (visible) void request(false);}, [visible]);

  return <section>
    <h2>Cópias do banco local</h2>
    <p>Diretório privado <code>nexus/foundation/backups</code> dentro dos dados locais.</p>
    <button type="button" disabled={busy} onClick={() => void request(true)}>Criar cópia verificada</button>
    <button type="button" disabled={busy} onClick={() => void request(false)}>Atualizar lista</button>
    <p>Frequência ativa · {schedule ? schedules[schedule] : "Indisponível"}</p>
    <p>Cópias programadas dependem do backend em execução. O limite local é de dez cópias.</p>
    <label>Frequência <select value={draft ?? schedule ?? "manual"} disabled={busy || !schedule}
      onChange={event => setDraft(event.target.value as Schedule)}>
      {Object.entries(schedules).map(([mode, label]) => <option value={mode} key={mode}>{label}</option>)}
    </select></label>
    <button type="button" disabled={busy || !draft || draft === schedule} onClick={() => void request(false, draft)}>
      Aplicar frequência
    </button>
    {busy && <p role="status">Consultando cópias…</p>}
    {message && <p role="status">{message}</p>}
    {error && <p role="alert">{error}</p>}
    {items?.length === 0 && <p>Nenhuma cópia registrada.</p>}
    {items && items.length > 0 && <ul>{items.map(item => <li key={item.name}>
      <code>{item.name}</code> · {Math.ceil(item.size / 1024)} KiB
    </li>)}</ul>}
  </section>;
}
