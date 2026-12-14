import { invoke } from "@tauri-apps/api/core";
import { useState } from "react";

const labels = {
  project: "Eventos de projeto", learning: "Propostas de aprendizado",
  "learning-review": "Revisões de aprendizado", benchmark: "Avaliações registradas",
};
type Snapshot = {
  summary: { day: string; zone: string; complete: boolean; unavailable: string[];
    sources: { category: keyof typeof labels; count: number; truncated: boolean; sha256: string }[] };
  preview_digest: string;
  saved: { entry_id: string; removal_digest: string; created_at: string; expires_at: string; current: boolean } | null;
};

function yesterday() {
  const date = new Date();
  date.setDate(date.getDate() - 1);
  return [date.getFullYear(), String(date.getMonth() + 1).padStart(2, "0"), String(date.getDate()).padStart(2, "0")].join("-");
}

export function DailyJournalPanel() {
  const [day, setDay] = useState(yesterday);
  const [zone, setZone] = useState(() => Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC");
  const [view, setView] = useState<Snapshot>();
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");

  function reset() { setView(undefined); setStatus(""); setError(""); }

  async function preview() {
    const data = await invoke<Snapshot>("backend_daily_journal", { action: "preview", payload: { day, zone } });
    if (data.summary.day !== day || data.summary.zone !== zone || !Array.isArray(data.summary.sources)) {
      throw new Error("Invalid journal preview");
    }
    setView(data);
  }

  async function act(action: "preview" | "save" | "forget") {
    setBusy(true);
    setError("");
    setStatus("");
    try {
      if (action === "save" && view) {
        const result = await invoke<{ created: boolean }>("backend_daily_journal", {
          action, payload: { day, zone, preview_digest: view.preview_digest, confirmed: true },
        });
        setStatus(result.created ? "Resumo guardado neste perfil local." : "Este resumo já estava guardado.");
      }
      if (action === "forget" && view?.saved) {
        if (!window.confirm("Excluir o resumo guardado para este dia e fuso?")) return;
        await invoke("backend_daily_journal", { action, payload: {
          day, zone, entry_id: view.saved.entry_id, removal_digest: view.saved.removal_digest, confirmed: true,
        } });
        setStatus("Resumo excluído.");
      }
      await preview();
    } catch {
      setView(undefined);
      setError("Não foi possível consultar ou confirmar o diário. Confira a data, o fuso e o Guardian e consulte novamente.");
    } finally {
      setBusy(false);
    }
  }

  return <details><summary>Diário espectral</summary>
    <fieldset disabled={busy}><legend>Resumo de atividade dos últimos 30 dias</legend>
      <label>Dia <input type="date" value={day} onChange={e => { reset(); setDay(e.target.value); }}/></label>
      <label>Fuso do diário <input maxLength={100} value={zone} onChange={e => { reset(); setZone(e.target.value); }}/></label>
      <button type="button" disabled={!day || !zone} onClick={() => void act("preview")}>Consultar atividade do dia</button>
      {view && <>
        <p>{view.summary.complete ? "Dia encerrado" : "Dia em andamento"}</p>
        <ul>{view.summary.sources.map(row => <li key={row.category}>
          {labels[row.category]} · {row.truncated ? `pelo menos ${row.count}` : row.count}
          <details><summary>SHA-256 dos registros consultados</summary><code>{row.sha256}</code></details>
        </li>)}</ul>
        {view.summary.unavailable.includes("developer") && <p>Atividade do Developer indisponível nesta instalação.</p>}
        {view.saved && <p>{view.saved.current ? "Resumo guardado e fontes atuais." : "As fontes mudaram desde o registro."}
          {" "}Retenção até {new Date(view.saved.expires_at).toLocaleDateString()}.</p>}
        {view.summary.complete && !view.saved && <button type="button" onClick={() => void act("save")}>Confirmar e guardar resumo</button>}
        {view.saved && <button type="button" onClick={() => void act("forget")}>Excluir resumo guardado</button>}
      </>}
    </fieldset>
    {status && <p role="status">{status}</p>}{error && <p role="alert">{error}</p>}
  </details>;
}
