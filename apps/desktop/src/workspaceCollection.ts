import { invoke } from "@tauri-apps/api/core";
import { useCallback, useEffect, useRef, useState } from "react";

export function validLocalCollection<T extends { id: string }>(
  data: unknown, limit: number, valid: (value: unknown) => value is T,
): data is T[] {
  return Array.isArray(data) && data.length <= limit && data.every(valid) &&
    data.every(item => typeof item.id === "string" && item.id.length > 0 && item.id.length <= 64) &&
    new Set(data.map(item => item.id)).size === data.length;
}

type CollectionName = "notes" | "decisions" | "tables" | "agenda";
const keys = {
  notes: "nexus.workspace.notes.v1",
  agenda: "nexus.agenda.v1",
  decisions: "nexus.workspace.decisions.v1",
  tables: "nexus.workspace.tables.v1",
} as const;

type Snapshot<T> = { revision: number; items: T[] };
type Legacy<T> = { raw: string; items: T[] };

export function parseCollectionSnapshot<T extends { id: string }>(
  value: unknown, limit: number, valid: (value: unknown) => value is T,
): Snapshot<T> {
  if (!value || typeof value !== "object" || !("revision" in value) || !("items" in value) ||
      typeof value.revision !== "number" || !Number.isSafeInteger(value.revision) || value.revision < 0 ||
      !validLocalCollection(value.items, limit, valid) || (value.revision === 0 && value.items.length !== 0)) {
    throw new Error("Invalid Workspace snapshot");
  }
  return { revision: value.revision, items: value.items };
}

export function useWorkspaceCollection<T extends { id: string }>(
  name: CollectionName, limit: number, valid: (value: unknown) => value is T,
) {
  const key = keys[name];
  const [snapshot, setSnapshot] = useState<Snapshot<T> | null>(null);
  const [legacy, setLegacy] = useState<Legacy<T> | null>(null);
  const [error, setError] = useState("");
  const [conflict, setConflict] = useState(false);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const operation = useRef(false);
  const generation = useRef(0);
  const ready = useRef(false);

  const refresh = useCallback(async () => {
    if (operation.current) return null;
    const id = ++generation.current;
    ready.current = false;
    setLoading(true);
    try {
      const response = await invoke<unknown>("backend_workspace_collection", { name, action: "read", payload: null });
      const next = parseCollectionSnapshot(response, limit, valid);
      let pending: Legacy<T> | null = null;
      if (next.revision === 0) {
        // Never silently merge legacy data into an existing/restored database.
        const raw = window.localStorage.getItem(key);
        if (raw !== null) {
          const items: unknown = JSON.parse(raw);
          if (!validLocalCollection(items, limit, valid)) throw new Error("Invalid legacy collection");
          if (items.length > 0) pending = { raw, items };
        }
      }
      if (generation.current !== id) return null;
      setSnapshot(next);
      setLegacy(pending);
      setConflict(false);
      setError("");
      ready.current = true;
      return next.items;
    } catch {
      if (generation.current === id) {
        setSnapshot(null);
        setLegacy(null);
        setError("Não foi possível carregar os dados. Confira o backend, o Guardian ou os dados antigos; nenhuma cópia será sobrescrita.");
      }
      return null;
    } finally {
      if (generation.current === id) setLoading(false);
    }
  }, [name, key, limit, valid]);

  useEffect(() => {
    void refresh();
    return () => { generation.current++; ready.current = false; };
  }, [refresh]);

  async function write(next: T[], migration: boolean) {
    if (operation.current || !ready.current || !snapshot || conflict) return false;
    if ((!migration && legacy) || (migration && (!legacy || snapshot.revision !== 0)) ||
        !validLocalCollection(next, limit, valid)) {
      setError("Dados inválidos ou importação dos dados antigos pendente.");
      return false;
    }
    operation.current = true;
    setSaving(true);
    try {
      if (migration && window.localStorage.getItem(key) !== legacy?.raw) {
        setConflict(true);
        ready.current = false;
        setError("Os dados antigos mudaram. Recarregue antes de importar.");
        return false;
      }
      const response = await invoke<unknown>("backend_workspace_collection", {
        name, action: "write", payload: { expected_revision: snapshot.revision, items: next },
      });
      const committed = parseCollectionSnapshot(response, limit, valid);
      if (committed.revision !== snapshot.revision + 1) throw new Error("Unexpected committed revision");
      // The API persists exactly the submitted items. Keep their references so
      // the note editor can recognize its just-saved, unchanged draft.
      setSnapshot({ revision: committed.revision, items: next });
      setLegacy(null);
      setConflict(false);
      setError("");
      // Preserve the original WebView copy for manual recovery; SQLite is authoritative.
      return true;
    } catch (failure) {
      // A transport failure may occur after a successful commit. Require a fresh
      // read before any retry; never fall back to writing stale localStorage.
      ready.current = false;
      setConflict(true);
      setError(String(failure).includes("HTTP 409")
        ? "Outra janela alterou os dados. Carregue a versão atual antes de salvar."
        : "Não foi possível confirmar a gravação. Recarregue os dados antes de tentar novamente.");
      return false;
    } finally {
      operation.current = false;
      setSaving(false);
    }
  }

  async function applyExternal(payload: { id: string; base_digest: string; expected_digest: string }) {
    if (name !== "notes" || operation.current || !ready.current || !snapshot || conflict || legacy) return null;
    operation.current = true;
    setSaving(true);
    try {
      const response = await invoke<unknown>("backend_workspace_vault_history", {
        action: "apply", payload: { ...payload, expected_revision: snapshot.revision, confirmed: true },
      });
      const committed = parseCollectionSnapshot(response, limit, valid);
      if (committed.revision !== snapshot.revision + 1 ||
          !committed.items.some(item => item.id === payload.id)) throw new Error("Invalid synchronized snapshot");
      setSnapshot(committed);
      setConflict(false);
      setError("");
      return committed.items;
    } catch {
      ready.current = false;
      setConflict(true);
      setError("Não foi possível confirmar a sincronização. Recarregue as notas e revise o arquivo novamente.");
      return null;
    } finally {
      operation.current = false;
      setSaving(false);
    }
  }

  return {
    applyExternal,
    items: snapshot?.items ?? [],
    save: (next: T[]) => write(next, false),
    refresh, conflict, error, saving, loading,
    migrationCount: legacy?.items.length ?? 0,
    migrate: () => legacy ? write(legacy.items, true) : Promise.resolve(false),
  };
}
