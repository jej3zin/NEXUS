import { invoke } from "@tauri-apps/api/core";
import { useState } from "react";

const labels: Record<string, string> = {
  ok: "A verificação rápida do SQLite passou.",
  needs_review: "O SQLite detectou um problema de integridade.",
  timeout: "A verificação atingiu o limite de tempo.",
  unavailable: "Não foi possível consultar o banco.",
};

const schemaLabels: Record<string, string> = {
  ok: "Esquema Foundation compatível.",
  needs_review: "O esquema do banco difere do esperado pelo Foundation.",
  timeout: "A verificação do esquema atingiu o limite de tempo.",
  unavailable: "O esquema do banco está indisponível.",
};

type BackupEstimate = { estimated_bytes: number; volume_free_bytes: number };
const mib = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 2 });

function formatMiB(bytes: number) {
  return `${mib.format(bytes / 1_048_576)} MiB`;
}

export function DatabaseCheckPanel() {
  const [status, setStatus] = useState("");
  const [backup, setBackup] = useState<BackupEstimate>();
  const [backupStatus, setBackupStatus] = useState("");
  const [creating, setCreating] = useState(false);
  const [busy, setBusy] = useState(false);
  async function check() {
    setBusy(true);
    setStatus("");
    setBackup(undefined);
    try {
      const result = await invoke<{ status: string; schema?: string; backup?: BackupEstimate }>("backend_database_check");
      const physicalStatus = labels[result.status] ?? labels.unavailable;
      const schemaStatus = result.schema ? schemaLabels[result.schema] : undefined;
      setBackup(result.backup);
      setStatus(schemaStatus ? `${physicalStatus} ${schemaStatus}` : physicalStatus);
    } catch {
      setStatus("Verificação indisponível. Confira o backend e o Guardian.");
    } finally {
      setBusy(false);
    }
  }

  async function createBackup() {
    if (!window.confirm("Criar uma cópia verificada do banco SQLite no diretório privado do Foundation?")) return;
    setCreating(true);
    setBackupStatus("");
    try {
      const result = await invoke<{ filename: string; directory: string }>("backend_database_backup", { confirmed: true });
      setBackupStatus(`Backup verificado em ${result.directory}/${result.filename}`);
    } catch (error) {
      setBackupStatus(String(error).includes("HTTP 409")
        ? "Já existe um backup em andamento ou o limite de 20 cópias foi atingido."
        : "Não foi possível confirmar a criação do backup. Confira o espaço em disco e o Guardian.");
    } finally {
      setCreating(false);
    }
  }

  return <section>
    <h2>Integridade do banco local</h2>
    <button disabled={busy || creating} onClick={() => void check()}>{busy ? "Verificando…" : "Verificar SQLite"}</button>
    {status && <p role="status">{status}</p>}
    {backup && <div>
      <h3>Prévia de backup</h3>
      <p>Cópia SQLite estimada: {formatMiB(backup.estimated_bytes)}.</p>
      <p>Espaço livre no volume do banco: {formatMiB(backup.volume_free_bytes)}.</p>
      {backup.estimated_bytes > backup.volume_free_bytes &&
        <p role="alert">O espaço livre neste volume é inferior ao tamanho estimado da cópia.</p>}
    </div>}
    <button disabled={busy || creating} onClick={() => void createBackup()}>
      {creating ? "Criando backup…" : "Criar backup SQLite"}
    </button>
    {backupStatus && <p role="status">{backupStatus}</p>}
  </section>;
}
