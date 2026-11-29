import { invoke } from "@tauri-apps/api/core";
import { useState } from "react";

const labels: Record<string, string> = {
  ok: "A verificação rápida do SQLite passou.",
  needs_review: "O SQLite detectou um problema de integridade.",
  timeout: "A verificação atingiu o limite de tempo.",
  unavailable: "Não foi possível consultar o banco.",
};

export function DatabaseCheckPanel() {
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  async function check() {
    setBusy(true);
    setStatus("");
    try {
      const result = await invoke<{ status: string }>("backend_database_check");
      setStatus(labels[result.status] ?? labels.unavailable);
    } catch {
      setStatus("Verificação indisponível. Confira o backend e o Guardian.");
    } finally {
      setBusy(false);
    }
  }

  return <section>
    <h2>Integridade do banco local</h2>
    <button disabled={busy} onClick={() => void check()}>{busy ? "Verificando…" : "Verificar SQLite"}</button>
    {status && <p role="status">{status}</p>}
  </section>;
}
