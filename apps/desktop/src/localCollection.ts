import { useState } from "react";

export function useLocalCollection<T>(key: string, limit: number, valid: (value: unknown) => value is T) {
  const [initial] = useState(() => {
    try {
      const data: unknown = JSON.parse(window.localStorage.getItem(key) ?? "[]");
      if (!Array.isArray(data) || data.length > limit || !data.every(valid)) {
        return { items: [] as T[], readable: false };
      }
      return { items: data as T[], readable: true };
    } catch {
      return { items: [] as T[], readable: false };
    }
  });
  const [items, setItems] = useState(initial.items);
  const [error, setError] = useState(initial.readable ? "" : "Não foi possível ler os dados locais.");
  function save(next: T[]) {
    if (!initial.readable || next.length > limit || !next.every(valid)) {
      setError("Dados inválidos, ilegíveis ou limite de armazenamento atingido.");
      return false;
    }
    try {
      window.localStorage.setItem(key, JSON.stringify(next));
      setItems(next);
      setError("");
      return true;
    } catch {
      setError("Não foi possível salvar. Os dados anteriores foram preservados.");
      return false;
    }
  }
  return { items, save, error };
}
