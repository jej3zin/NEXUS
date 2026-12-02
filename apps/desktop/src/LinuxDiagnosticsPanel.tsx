import { invoke } from "@tauri-apps/api/core";
import { useState } from "react";

type Diagnostics = {
  kernel: { release: string; architecture: string };
  backend_pid: number;
  data: { database: boolean; vault: boolean };
  tools: Record<string, boolean>;
};

export function LinuxDiagnosticsPanel() {
  const [data, setData] = useState<Diagnostics | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function refresh() {
    setBusy(true);
    setData(null);
    setError("");
    try {
      setData(await invoke<Diagnostics>("backend_linux_diagnostics"));
    } catch {
      setError("Diagnóstico Linux indisponível.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <h2>Diagnóstico Linux</h2>
      <button disabled={busy} onClick={() => void refresh()}>
        {busy ? "Consultando…" : "Consultar diagnóstico Linux"}
      </button>
      {error && <p role="alert">{error}</p>}
      {data && (
        <dl>
          <dt>Kernel</dt><dd>{data.kernel.release} ({data.kernel.architecture})</dd>
          <dt>Processo do backend</dt><dd>{data.backend_pid}</dd>
          <dt>Banco SQLite</dt><dd>{data.data.database ? "Presente" : "Ausente"}</dd>
          <dt>Vault</dt><dd>{data.data.vault ? "Presente" : "Ausente"}</dd>
          {Object.entries(data.tools).map(([name, available]) => (
            <div key={name}><dt>{name}</dt><dd>{available ? "Detectado" : "Não detectado"}</dd></div>
          ))}
        </dl>
      )}
    </section>
  );
}
