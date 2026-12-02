import { invoke } from "@tauri-apps/api/core";
import { useState } from "react";

type Preview = { revision: string; protected: string[]; eligible: {filename: string; bytes: number}[] };

export function BackupRetention({ onChange, disabled }: { onChange: () => void; disabled: boolean }) {
  const [keep, setKeep] = useState(5);
  const [plan, setPlan] = useState<Preview>();
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");

  async function preview() {
    setBusy(true);
    setPlan(undefined);
    setStatus("");
    try {
      setPlan(await invoke<Preview>("backend_database_backups", {retention: {keep}}));
    } catch {
      setStatus("Não foi possível consultar a retenção.");
    } finally {
      setBusy(false);
    }
  }

  async function remove(filename: string) {
    if (!plan || busy || !window.confirm(`Excluir permanentemente o backup ${filename}?`)) return;
    setBusy(true);
    setStatus("");
    try {
      await invoke("backend_database_backups", {retention: {keep, filename, revision: plan.revision, confirmed: true}});
      setStatus(`Backup excluído: ${filename}.`);
    } catch (error) {
      setStatus(String(error).includes("409")
        ? "A prévia mudou, outra operação está em andamento ou a cópia protegida requer verificação."
        : "Não foi possível confirmar a exclusão. Consulte a lista atual.");
    } finally {
      onChange();
      setPlan(undefined);
      setBusy(false);
    }
  }

  return <details><summary>Retenção de backups</summary>
    <fieldset disabled={busy || disabled}><legend>Cópias mais recentes a preservar</legend>
      <input type="number" aria-label="Quantidade de backups a preservar" min={1} max={20} value={keep}
        onChange={event => {setKeep(Number(event.target.value)); setPlan(undefined);}}/>
      <button disabled={!Number.isInteger(keep) || keep < 1 || keep > 20} onClick={() => void preview()}>Calcular prévia</button>
      {plan && <>
        <p>{plan.protected.length} cópias protegidas. {plan.eligible.length} cópias excedentes.</p>
        {plan.eligible.length > 0 && <ul>{plan.eligible.map(row => <li key={row.filename}>
          <code>{row.filename}</code> · {(row.bytes / 2**20).toFixed(2)} MiB{" "}
          <button aria-label={`Excluir backup ${row.filename}`} onClick={() => void remove(row.filename)}>Excluir esta cópia</button>
        </li>)}</ul>}
      </>}
    </fieldset>
    {status && <p role="status">{status}</p>}
  </details>;
}
