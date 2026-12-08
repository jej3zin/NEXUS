import { invoke } from "@tauri-apps/api/core";
import { useEffect, useRef, useState } from "react";
import { decodeArchivePage, archiveText, type ArchivePage } from "./importedAgendaContract";

type Kind = "scheduled_jobs" | "notifications";

export function ImportedAgenda() {
  const [kind, setKind] = useState<Kind>("scheduled_jobs");
  const [page, setPage] = useState<ArchivePage | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const serial = useRef(0);
  const inFlight = useRef(false);
  useEffect(() => () => { serial.current += 1; inFlight.current = false; }, []);

  async function load(after = "") {
    if (inFlight.current) return;
    inFlight.current = true;
    const ticket = ++serial.current;
    setBusy(true);
    setError("");
    setPage(null);
    try {
      const value = await invoke<unknown>("backend_agenda_import", { kind, after });
      const decoded = decodeArchivePage(value, after);
      if (serial.current === ticket) setPage(decoded);
    } catch {
      if (serial.current === ticket) setError("Não foi possível carregar a agenda importada. Verifique o Guardian e tente novamente.");
    } finally {
      if (serial.current === ticket) {
        inFlight.current = false;
        setBusy(false);
      }
    }
  }

  function clear() {
    serial.current += 1;
    inFlight.current = false;
    setPage(null);
    setBusy(false);
    setError("");
  }

  return <section aria-label="Agenda importada" aria-busy={busy}>
    <h3>Agenda importada</h3>
    <p>Arquivo histórico somente para consulta. Nenhum registro importado dispara avisos ou altera os eventos atuais.</p>
    <label>Tipo de registro <select value={kind} disabled={busy} onChange={event => {
      clear();
      setKind(event.target.value as Kind);
    }}>
      <option value="scheduled_jobs">Lembretes legados</option>
      <option value="notifications">Histórico de notificações</option>
    </select></label>
    <button type="button" disabled={busy} onClick={() => void load()}>Carregar agenda importada</button>
    <button type="button" onClick={clear}>Limpar consulta</button>
    {busy && <p role="status">Consultando arquivo…</p>}
    {error && <p role="alert">{error}</p>}
    {page && <>
      <p role="status">{page.items.length} registros nesta página.</p>
      {page.items.length === 0 && <p>Nenhum registro importado.</p>}
      <ul>{page.items.map(item => <li key={item.id}>
        <strong>{archiveText(item.title)}</strong>
        {kind === "scheduled_jobs" ? <>
          {" · "}{archiveText(item.next_run_at)}{" · "}{archiveText(item.timezone_name)}
          {" · Prioridade "}{archiveText(item.priority)}
          {" · "}{item.paused === 1 ? "Pausado no legado" : item.enabled === 1 ? "Ativo no legado (inativo aqui)" : "Inativo ou estado desconhecido no legado"}
        </> : <>{" · "}{archiveText(item.created_at)}{" · "}{archiveText(item.message)}</>}
      </li>)}</ul>
      {page.next && <button type="button" disabled={busy} onClick={() => void load(page.next ?? "")}>Próxima página</button>}
    </>}
  </section>;
}
