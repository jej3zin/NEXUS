import { invoke } from "@tauri-apps/api/core";
import { useEffect, useState } from "react";
import { entryKey, parseVaultScanPage, vaultStatuses, type VaultScanEntry } from "./workspaceVaultMonitor";

export function WorkspaceVaultMonitor({ visible }: { visible: boolean }) {
  const [automatic, setAutomatic] = useState(false);
  const [manual, setManual] = useState(false);
  const [entries, setEntries] = useState<VaultScanEntry[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  const [updated, setUpdated] = useState<string | null>(null);

  useEffect(() => {
    if (!visible) {
      setAutomatic(false);
      setManual(false);
      setBusy(false);
      setEntries(null);
      setUpdated(null);
      setStatus("");
      return;
    }
    if (!automatic && !manual) {
      setBusy(false);
      return;
    }
    let active = true;
    let timer: number | undefined;
    let cursor = "";
    let collected: VaultScanEntry[] = [];
    let pages = 0;
    async function scan() {
      if (!active) return;
      setBusy(true);
      try {
        const result = await invoke<unknown>("backend_workspace_vault_history", {
          action: "scan", payload: { confirmed: true, cursor },
        });
        if (!active) return;
        const page = parseVaultScanPage(result, cursor);
        pages++;
        collected = [...collected, ...page.entries];
        if (pages > 20 || collected.length > 1000) throw new Error("Vault scan capacity exceeded");
        if (page.next_cursor !== null) {
          cursor = page.next_cursor;
          timer = window.setTimeout(() => void scan(), 1000);
          return;
        }
        setEntries(collected);
        setUpdated(new Date().toLocaleString("pt-BR"));
        setStatus("Consulta concluída. Nenhum arquivo foi alterado.");
        setBusy(false);
        if (automatic) {
          cursor = "";
          collected = [];
          pages = 0;
          timer = window.setTimeout(() => void scan(), 30000);
        } else {
          setManual(false);
        }
      } catch {
        if (!active) return;
        setEntries(null);
        setUpdated(null);
        setStatus("Monitor interrompido: confira o backend, o Guardian e o vault. Reative manualmente.");
        setAutomatic(false);
        setManual(false);
        setBusy(false);
      }
    }
    setStatus("");
    void scan();
    return () => {
      active = false;
      if (timer !== undefined) window.clearTimeout(timer);
    };
  }, [automatic, manual, visible]);

  const pending = entries?.filter(entry => entry.status !== "unchanged") ?? [];
  return <section aria-busy={busy}>
    <h2>Sincronização supervisionada do vault</h2>
    <p>Monitora somente exportações registradas. Nenhuma alteração é aplicada sem revisão.</p>
    <button type="button" disabled={!visible || automatic || manual} onClick={() => setManual(true)}>Verificar alterações do vault</button>
    <button type="button" disabled={!visible || manual} aria-pressed={automatic} onClick={() => setAutomatic(value => !value)}>
      {automatic ? "Desativar monitoramento automático" : "Ativar monitoramento automático"}
    </button>
    {manual && <button type="button" onClick={() => setManual(false)}>Cancelar consulta</button>}
    {busy && <p>Verificando exportações…</p>}
    {status && <p role="status">{status}</p>}
    {updated && <p>Última consulta completa: {updated}</p>}
    {entries && <>
      <p>{entries.length} exportações verificadas · {pending.length} divergências</p>
      {pending.length > 0 && <details>
        <summary>Divergências encontradas ({pending.length})</summary>
        <ul>{pending.map(entry => <li key={entryKey(entry)}>
          <strong>{entry.title}</strong> — {vaultStatuses[entry.status]}{entry.archived ? " · Arquivada" : ""}
          <p>{entry.filename}</p>
        </li>)}</ul>
        <p>Abra a nota correspondente e consulte o histórico do vault para revisar, exportar ou recuperar a versão.</p>
      </details>}
    </>}
  </section>;
}
