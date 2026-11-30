import { useState } from "react";

export function useLocalCollection<T>(key: string, limit: number, valid: (value: unknown) => value is T) {
  function read() {
    const raw = window.localStorage.getItem(key);
    const data: unknown = JSON.parse(raw ?? "[]");
    if (!Array.isArray(data) || data.length > limit || !data.every(valid)) {
      throw new Error("Invalid local collection");
    }
    return { items: data as T[], raw };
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

  function save(next: T[]) {
    if (!snapshot || next.length > limit || !next.every(valid)) {
      setError("Dados inválidos, ilegíveis ou limite de armazenamento atingido.");
      return false;
    }
    try {
      if (window.localStorage.getItem(key) !== snapshot.raw) {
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
    } catch {
      setError("Não foi possível salvar. Os dados anteriores foram preservados.");
      return false;
    }
  }
  return { items: snapshot?.items ?? [], save, refresh, conflict, error };
}
