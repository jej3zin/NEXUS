import { invoke } from "@tauri-apps/api/core";
import { useRef, useState } from "react";

type Content = { title: string; markdown: string };
type SavedNote = Content & { id: string };
type ExportStatus = "unchanged" | "local_changed" | "external_changed" | "conflict" | "missing" | "invalid";
type Checkpoint = { digest: string; created_at: string };
type ExportEntry = {
  base_digest: string; base: Content; created_at: string; filename: string;
  status: ExportStatus; external?: Content; external_digest?: string; checkpoints: Checkpoint[];
};
const labels: Record<ExportStatus, string> = {
  unchanged: "Sincronizado", local_changed: "Alteração local", external_changed: "Alteração externa",
  conflict: "Conflito de edição", missing: "Arquivo ausente", invalid: "Arquivo inválido ou inseguro",
};

export function WorkspaceVaultHistory({ note, disabled, onReview, onApply }: {
  note: SavedNote; disabled: boolean; onReview: (base: Content, external: Content) => void;
  onApply: (base: string, digest: string) => Promise<boolean>;
}) {
  const [entries, setEntries] = useState<ExportEntry[] | null>(null);
  const [cursor, setCursor] = useState<string | null>(null);
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  const running = useRef(false);
  const [pending, setPending] = useState<{ base: string; digest: string } | null>(null);
  const [applyPending, setApplyPending] = useState<{ base: string; digest: string } | null>(null);
  async function call<T>(action: string, payload: object) {
    return invoke<T>("backend_workspace_vault_history", { action, payload });
  }
  async function load(next: string | null = null) {
    const result = await call<{ exports: ExportEntry[]; next_cursor: string | null }>("history", {
      id: note.id, title: note.title, markdown: note.markdown, confirmed: true, cursor: next,
    });
    if (!Array.isArray(result.exports) || result.exports.length > 20 ||
        (result.next_cursor !== null && (!/^[0-9a-f]{64}$/.test(result.next_cursor) ||
          result.next_cursor === next || result.exports.at(-1)?.base_digest !== result.next_cursor))) {
      throw new Error("Invalid history");
    }
    setEntries(previous => next ? [...(previous ?? []), ...result.exports] : result.exports);
    setCursor(result.next_cursor);
    setPending(null);
    setApplyPending(null);
  }
  async function run(action: () => Promise<void>) {
    if (running.current || disabled) return;
    running.current = true;
    setBusy(true);
    setStatus("");
    try {
      await action();
    } catch (error) {
      setEntries(null);
      setCursor(null);
      setPending(null);
      setApplyPending(null);
      setStatus(String(error).includes("HTTP 409")
        ? "O arquivo mudou, já existe ou o limite foi atingido. Recarregue o histórico."
        : "Não foi possível concluir. Confira o vault e o Guardian e recarregue o histórico.");
    } finally {
      running.current = false;
      setBusy(false);
    }
  }
  return <details>
    <summary>Histórico e recuperação do vault</summary>
    <p>Compare versões e preserve cópias de arquivos externos no banco local. A restauração nunca substitui arquivos existentes.</p>
    <button type="button" disabled={disabled || busy} onClick={() => void run(load)}>Consultar histórico do vault</button>
    {status && <p role="status">{status}</p>}
    {entries?.length === 0 && <p>Nenhuma exportação registrada para esta nota.</p>}
    {entries?.map(entry => <details key={entry.base_digest}>
      <summary>{labels[entry.status]} · {entry.base.title} · {new Date(entry.created_at).toLocaleString("pt-BR")}</summary>
      <p>{entry.filename}</p>
      <h4>Base de sincronização</h4>
      <pre>{entry.base.markdown}</pre>
      {entry.external && <>
        <h4>Arquivo externo: {entry.external.title}</h4>
        <pre>{entry.external.markdown}</pre>
        {(entry.status === "external_changed" || entry.status === "conflict") &&
          <button type="button" disabled={disabled || busy} onClick={() => {
            if (entry.external) onReview(entry.base, entry.external);
          }}>Comparar e revisar alteração externa</button>}
        {entry.status === "external_changed" && entry.external_digest && <button type="button"
          disabled={disabled || busy} onClick={() => {
            if (entry.external_digest) setApplyPending({ base: entry.base_digest, digest: entry.external_digest });
          }}>Preparar sincronização da alteração externa</button>}
        {applyPending?.base === entry.base_digest && <div>
          <p>Aplicar exatamente a alteração exibida à nota salva, preservando o conteúdo anterior e uma cópia do arquivo externo?</p>
          <button type="button" disabled={disabled || busy} onClick={() => void run(async () => {
            const applied = await onApply(applyPending.base, applyPending.digest);
            setApplyPending(null);
            if (!applied) throw new Error("Synchronization not confirmed");
          })}>Confirmar sincronização externa</button>
          <button type="button" disabled={disabled || busy} onClick={() => setApplyPending(null)}>Cancelar sincronização</button>
        </div>}
        {entry.external_digest && <button type="button" disabled={disabled || busy} onClick={() => void run(async () => {
          await call("checkpoint", {
            id: note.id, base_digest: entry.base_digest, expected_digest: entry.external_digest, confirmed: true,
          });
          await load();
          setStatus("Cópia de segurança do arquivo externo registrada no SQLite.");
        })}>Criar cópia de segurança externa</button>}
      </>}
      {entry.status === "missing" && <button type="button" disabled={disabled || busy}
        onClick={() => setPending({ base: entry.base_digest, digest: entry.base_digest })}>Preparar restauração da exportação original</button>}
      <h4>Cópias de segurança ({entry.checkpoints.length})</h4>
      {entry.checkpoints.map(checkpoint => <div key={checkpoint.digest}>
        <small>{new Date(checkpoint.created_at).toLocaleString("pt-BR")} · {checkpoint.digest.slice(0, 12)}</small>
        {entry.status === "missing" && <button type="button" disabled={disabled || busy}
          onClick={() => setPending({ base: entry.base_digest, digest: checkpoint.digest })}>Preparar restauração da cópia</button>}
      </div>)}
      {pending?.base === entry.base_digest && <div>
        <p>Restaurar a versão {pending.digest.slice(0, 12)} somente se o arquivo continuar ausente?</p>
        <button type="button" disabled={disabled || busy} onClick={() => void run(async () => {
          await call("restore", { id: note.id, base_digest: pending.base, checkpoint_digest: pending.digest, confirmed: true });
          await load();
          setStatus("Arquivo restaurado sem sobrescrever arquivos existentes.");
        })}>Confirmar restauração</button>
        <button type="button" disabled={disabled || busy} onClick={() => setPending(null)}>Cancelar</button>
      </div>}
    </details>)}
    {cursor && <button type="button" disabled={disabled || busy} onClick={() => void run(() => load(cursor))}>Carregar mais exportações</button>}
  </details>;
}
