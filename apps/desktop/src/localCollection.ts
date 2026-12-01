import { useRef, useState } from "react";

export function validLocalCollection<T extends { id: string }>(
  data: unknown, limit: number, valid: (value: unknown) => value is T,
): data is T[] {
  return Array.isArray(data) && data.length <= limit && data.every(valid) &&
    data.every(item => typeof item.id === "string" && item.id.length > 0 && item.id.length <= 64) &&
    new Set(data.map(item => item.id)).size === data.length;
}

export function useLocalCollection<T extends { id: string }>(key: string, limit: number, valid: (value: unknown) => value is T) {
  function read() {
    const raw = window.localStorage.getItem(key);
    const data: unknown = JSON.parse(raw ?? "[]");
    if (!validLocalCollection(data, limit, valid)) {
      throw new Error("Invalid local collection");
    }
    return { items: data, raw };
  }

  const [snapshot, setSnapshot] = useState(() => {
    try {
      return read();
    } catch {
      return null;
    }
  });
  const [error, setError] = useState(snapshot ? "" : "Não foi possível ler os dados locais.");
  const [conflict, setConflict] = useState(false);

  function refresh() {
    try {
      const current = read();
      setSnapshot(current);
      setConflict(false);
      setError("");
      return current.items;
    } catch {
      setError("Não foi possível ler os dados locais.");
      return null;
    }
  }

  const saveInProgress = useRef(false);
  const [saving, setSaving] = useState(false);

  async function save(next: T[]) {
    if (saveInProgress.current) return false;
    if (!snapshot || !validLocalCollection(next, limit, valid)) {
      setError("Dados inválidos, ilegíveis ou limite de armazenamento atingido.");
      return false;
    }
    function commit(expectedRaw: string | null) {
      if (window.localStorage.getItem(key) !== expectedRaw) {
        setConflict(true);
        setError("Outra janela alterou os dados. Carregue a versão atual antes de salvar.");
        return false;
      }
      const raw = JSON.stringify(next);
      window.localStorage.setItem(key, raw);
      setSnapshot({ items: next, raw });
      setConflict(false);
      setError("");
      return true;
    }

    saveInProgress.current = true;
    setSaving(true);
    try {
      const locks = navigator.locks;
      return locks
        ? await locks.request(key, () => commit(snapshot.raw))
        : commit(snapshot.raw);
    } catch {
      setError("Não foi possível salvar. Os dados anteriores foram preservados.");
      return false;
    } finally {
      saveInProgress.current = false;
      setSaving(false);
    }
  }
  return { items: snapshot?.items ?? [], save, refresh, conflict, error, saving };
}
