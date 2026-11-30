import { invoke } from "@tauri-apps/api/core";
import { useState } from "react";

type MemoryMatch = { id: string; content: string };

export function WorkspaceMemoryLink({ memoryId, onChange }: {
  memoryId: string;
  onChange: (id: string) => void;
}) {
  const [query, setQuery] = useState("");
  const [matches, setMatches] = useState<MemoryMatch[]>([]);
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  const linked = matches.find(match => match.id === memoryId);

  async function search() {
    const text = query.trim();
    if (!text || busy) return;
    setBusy(true);
    setStatus("");
    setMatches([]);
    try {
      const result = await invoke<{ items: MemoryMatch[] }>("backend_advanced_memory", {
        action: "search", item: "", payload: { query: text, include_archived: false },
      });
      setMatches(result.items);
      if (!result.items.length) setStatus("Nenhuma memória encontrada.");
    } catch {
      setStatus("Memórias indisponíveis. Confira o backend e o Guardian.");
    } finally {
      setBusy(false);
    }
  }

  return <details>
    <summary>Vínculo com memória{memoryId ? " · vinculada" : ""}</summary>
    {memoryId && <p>
      {linked ? linked.content.slice(0, 120) : memoryId}{" "}
      <button type="button" onClick={() => onChange("")}>Remover vínculo</button>
    </p>}
    <form onSubmit={event => { event.preventDefault(); void search(); }}>
      <label>Buscar memória para vincular <input maxLength={500} value={query} disabled={busy}
        onChange={event => setQuery(event.target.value)}/></label>
      <button disabled={busy || !query.trim()}>Buscar memórias</button>
    </form>
    {busy && <p role="status">Buscando memórias…</p>}
    {status && <p role="status">{status}</p>}
    {matches.length > 0 && <ul>{matches.map(match => <li key={match.id}>
      <button type="button" disabled={memoryId === match.id} onClick={() => onChange(match.id)}>
        {match.content.slice(0, 120)}
      </button>
    </li>)}</ul>}
  </details>;
}
