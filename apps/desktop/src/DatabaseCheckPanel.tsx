import { MaintenanceReportPanel } from "./MaintenanceReportPanel";
import { BackupRetention } from "./BackupRetention";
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
type BackupSummary = { filename: string; bytes: number; modified_at: number };
type DatabaseReport = { status: string; schema?: string; backup?: BackupEstimate };

function describeReport(report: DatabaseReport) {
  const physicalStatus = labels[report.status] ?? labels.unavailable;
  const schemaStatus = report.schema ? schemaLabels[report.schema] : undefined;
  return schemaStatus ? `${physicalStatus} ${schemaStatus}` : physicalStatus;
}

const mib = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 2 });

function formatMiB(bytes: number) {
  return `${mib.format(bytes / 1_048_576)} MiB`;
}

export function DatabaseCheckPanel({visible}: {visible: boolean}) {
  const [status, setStatus] = useState("");
  const [backup, setBackup] = useState<BackupEstimate>();
  const [backupStatus, setBackupStatus] = useState("");
  const [snapshots, setSnapshots] = useState<BackupSummary[]>();
  const [inspection, setInspection] = useState("");
  const [inspecting, setInspecting] = useState(false);
  const [creating, setCreating] = useState(false);
  const [busy, setBusy] = useState(false);
  async function check() {
    setBusy(true);
    setStatus("");
    setBackup(undefined);
    try {
      const result = await invoke<DatabaseReport>("backend_database_check");
      setBackup(result.backup);
      setStatus(describeReport(result));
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
      setSnapshots(undefined);
      setInspection("");
      setBackupStatus(`Backup verificado em ${result.directory}/${result.filename}`);
    } catch (error) {
      setBackupStatus(String(error).includes("HTTP 409")
        ? "Já existe um backup em andamento ou o limite de 20 cópias foi atingido."
        : "Não foi possível confirmar a criação do backup. Confira o espaço em disco e o Guardian.");
    } finally {
      setCreating(false);
    }
  }

  async function inspectBackup(filename?: string) {
    setInspecting(true);
    setInspection("");
    try {
      if (filename) {
        const report = await invoke<DatabaseReport>("backend_database_backups", { filename });
        setInspection(`${filename}: ${describeReport(report)}`);
      } else {
        setSnapshots(undefined);
        const result = await invoke<{ items: BackupSummary[] }>("backend_database_backups");
        setSnapshots(result.items);
      }
    } catch {
      setInspection("Não foi possível consultar os backups. Confira o backend e o Guardian.");
    } finally {
      setInspecting(false);
    }
  }

  const [recovering, setRecovering] = useState(false);
  async function prepareRecovery(filename: string) {
    if (!window.confirm("Preparar uma cópia separada para recuperação? O banco em uso permanece intacto.")) return;
    setRecovering(true);
    setInspection("");
    try {
      const result = await invoke<{ filename: string; directory: string }>("backend_database_recovery", {
        filename, confirmed: true,
      });
      setInspection(`Cópia de recuperação em ${result.directory}/${result.filename}. Siga o guia de recuperação para usá-la.`);
    } catch (error) {
      setInspection(String(error).includes("HTTP 409")
        ? "A cópia já existe, o limite foi atingido ou outra operação está em andamento."
        : "Não foi possível confirmar a preparação da cópia de recuperação.");
    } finally {
      setRecovering(false);
    }
  }

  const maintenanceBusy = busy || creating || inspecting || recovering;

  return <section>
    <h2>Integridade do banco local</h2>
    <button disabled={maintenanceBusy} onClick={() => void check()}>{busy ? "Verificando…" : "Verificar SQLite"}</button>
    {status && <p role="status">{status}</p>}
    {backup && <div>
      <h3>Prévia de backup</h3>
      <p>Cópia SQLite estimada: {formatMiB(backup.estimated_bytes)}.</p>
      <p>Espaço livre no volume do banco: {formatMiB(backup.volume_free_bytes)}.</p>
      {backup.estimated_bytes > backup.volume_free_bytes &&
        <p role="alert">O espaço livre neste volume é inferior ao tamanho estimado da cópia.</p>}
    </div>}
    <button disabled={maintenanceBusy} onClick={() => void createBackup()}>
      {creating ? "Criando backup…" : "Criar backup SQLite"}
    </button>
    {backupStatus && <p role="status">{backupStatus}</p>}
    <button disabled={maintenanceBusy} onClick={() => void inspectBackup()}>Listar backups</button>
    {snapshots?.length === 0 && <p role="status">Nenhum backup gerenciado encontrado.</p>}
    {!!snapshots?.length && <ul>{snapshots.map(snapshot => <li key={snapshot.filename}>
      <code>{snapshot.filename}</code> · {formatMiB(snapshot.bytes)} · {new Date(snapshot.modified_at * 1000).toLocaleString("pt-BR")}{" "}
      <button disabled={maintenanceBusy} onClick={() => void inspectBackup(snapshot.filename)}
        aria-label={`Verificar ${snapshot.filename}`}>Verificar backup</button>
      <button disabled={maintenanceBusy} onClick={() => void prepareRecovery(snapshot.filename)}
        aria-label={`Preparar recuperação de ${snapshot.filename}`}>Preparar recuperação</button>
    </li>)}</ul>}
    <MaintenanceReportPanel visible={visible}/>
    <BackupRetention disabled={maintenanceBusy} onChange={() => {setSnapshots(undefined); setInspection("");}}/>
    {inspection && <p role="status">{inspection}</p>}
  </section>;
}
