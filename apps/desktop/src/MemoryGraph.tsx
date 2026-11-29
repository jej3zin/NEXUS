import { invoke } from "@tauri-apps/api/core";
import { useEffect, useRef, useState } from "react";

type Node = { id: string; excerpt: string };
type Edge = { left: string; right: string; kind: "registered" | "topic"; reason: string };
type Overview = { nodes: Node[]; edges: Edge[]; next_offset: number | null; partial_edges: boolean };
type Detail = { id: string; content: string; source: string; created_at: string; topics: string[] };

const relationNames: Record<string, string> = {
  supports: "Apoia", contradicts: "Contradiz", relates: "Relaciona-se", duplicates: "Duplica",
};
const pageSize = 30;

function reason(edge: Edge) {
  return edge.kind === "topic" ? `Tema compartilhado: ${edge.reason}` : `Relação registrada: ${relationNames[edge.reason] ?? edge.reason}`;
}

export function MemoryGraph({ revision }: { revision: number }) {
  const [mode, setMode] = useState<"graph" | "list">("graph");
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("");
  const [offset, setOffset] = useState(0);
  const [refresh, setRefresh] = useState(0);
  const [graph, setGraph] = useState<Overview>();
  const [detail, setDetail] = useState<Detail>();
  const [zoom, setZoom] = useState(1);
  const [status, setStatus] = useState("");
  const [loading, setLoading] = useState(false);
  const viewport = useRef<HTMLDivElement>(null);
  const selectedRequest = useRef(0);

  useEffect(() => {
    let active = true;
    selectedRequest.current += 1;
    setLoading(true);
    setGraph(undefined);
    setDetail(undefined);
    setStatus("Carregando memórias…");
    invoke<Overview>("backend_advanced_memory", {
      action: "graph-overview", item: "", payload: { query: filter, offset },
    }).then(result => {
      if (!active) return;
      setGraph(result);
      setStatus(result.nodes.length ? "" : "Nenhuma memória encontrada.");
    }).catch(() => {
      if (active) setStatus("Grafo indisponível. Confira o Guardian.");
    }).finally(() => {
      if (active) setLoading(false);
    });
    return () => { active = false; };
  }, [filter, offset, revision, refresh]);

  async function open(id: string) {
    const request = ++selectedRequest.current;
    setDetail(undefined);
    setStatus("Carregando memória…");
    try {
      const next = await invoke<Detail>("backend_advanced_memory", { action: "graph-detail", item: id, payload: {} });
      if (request !== selectedRequest.current) return;
      setDetail(next);
      setStatus("");
    } catch {
      if (request === selectedRequest.current) setStatus("Memória indisponível. Pode ter sido arquivada.");
    }
  }

  function resetView() {
    setZoom(1);
    viewport.current?.scrollTo(0, 0);
    selectedRequest.current += 1;
    setDetail(undefined);
    setStatus("");
  }

  const nodes = graph?.nodes ?? [];
  const selected = detail?.id;
  const adjacent = (graph?.edges ?? []).filter(edge => edge.left === selected || edge.right === selected);
  const neighbors = new Set(adjacent.map(edge => edge.left === selected ? edge.right : edge.left));
  const spacing = 88 * zoom;
  const position = (index: number) => ({ x: (index % 5 + .5) * spacing, y: (Math.floor(index / 5) + .5) * spacing });
  const indices = new Map(nodes.map((node, index) => [node.id, index]));

  return (
    <div className="memory-graph">
      <div className="memory-graph-controls">
        <button aria-pressed={mode === "graph"} onClick={() => setMode("graph")}>Grafo</button>
        <button aria-pressed={mode === "list"} onClick={() => setMode("list")}>Lista</button>
      </div>
      <form onSubmit={event => { event.preventDefault(); setOffset(0); setFilter(query.trim()); setRefresh(value => value + 1); }}>
        <label>Buscar texto ou tema <input value={query} maxLength={500} onChange={event => setQuery(event.target.value)}/></label>
        <button disabled={loading}>Buscar memórias</button>
      </form>
      {status && <p role="status">{status}</p>}
      {graph && nodes.length > 0 && (
        <>
          {(offset > 0 || graph.next_offset !== null || graph.partial_edges) && (
            <p>Visão parcial. As conexões exibidas pertencem à página atual.</p>
          )}
          {mode === "graph" ? (
            <>
              <div className="memory-graph-controls">
                <button aria-label="Afastar" disabled={zoom <= .75} onClick={() => setZoom(value => value - .25)}>−</button>
                <button aria-label="Aproximar" disabled={zoom >= 2} onClick={() => setZoom(value => value + .25)}>+</button>
                <button onClick={resetView}>Centralizar e limpar seleção</button>
                <button aria-label="Mover para a esquerda" onClick={() => viewport.current?.scrollBy(-spacing, 0)}>←</button>
                <button aria-label="Mover para a direita" onClick={() => viewport.current?.scrollBy(spacing, 0)}>→</button>
                <button aria-label="Mover para cima" onClick={() => viewport.current?.scrollBy(0, -spacing)}>↑</button>
                <button aria-label="Mover para baixo" onClick={() => viewport.current?.scrollBy(0, spacing)}>↓</button>
              </div>
              <p className="memory-graph-legend"><span>Relação registrada</span><span>Tema compartilhado</span></p>
              <div className="memory-graph-viewport" ref={viewport} tabIndex={0} aria-label="Área rolável do grafo">
                <div className="memory-graph-stage" style={{ width: spacing * 5, height: spacing * Math.ceil(nodes.length / 5) }}>
                  {graph.edges.map((edge, index) => {
                    const left = position(indices.get(edge.left)!);
                    const right = position(indices.get(edge.right)!);
                    const dx = right.x - left.x;
                    const dy = right.y - left.y;
                    return <span key={index} title={reason(edge)} className={`memory-edge memory-edge--${edge.kind}`} aria-hidden="true"
                      style={{ left: left.x, top: left.y, width: Math.hypot(dx, dy), transform: `rotate(${Math.atan2(dy, dx)}rad)` }}/>;
                  })}
                  {nodes.map((node, index) => {
                    const point = position(index);
                    return <button key={node.id} className="memory-node" aria-pressed={selected === node.id}
                      data-neighbor={neighbors.has(node.id)} aria-label={node.excerpt} title={node.excerpt}
                      style={{ left: point.x, top: point.y }} onClick={() => void open(node.id)}>{offset + index + 1}</button>;
                  })}
                </div>
              </div>
            </>
          ) : (
            <ul>{nodes.map(node => <li key={node.id}>
              <button aria-pressed={node.id === selected} onClick={() => void open(node.id)}>{node.excerpt}</button>
            </li>)}</ul>
          )}
        </>
      )}
      {graph && (offset > 0 || graph.next_offset !== null) && (
        <div className="memory-graph-controls">
          <button disabled={offset === 0} onClick={() => setOffset(value => Math.max(0, value - pageSize))}>Página anterior</button>
          <button disabled={graph.next_offset === null} onClick={() => setOffset(graph.next_offset ?? offset)}>Próxima página</button>
        </div>
      )}
      {detail && (
        <aside className="memory-graph-detail" aria-label="Detalhes da memória">
          <h3>Memória selecionada</h3>
          <p className="memory-graph-content">{detail.content}</p>
          <p>Origem: {detail.source} · {new Date(detail.created_at).toLocaleString("pt-BR")}</p>
          {detail.topics.length > 0 && <p>Temas: {detail.topics.join(", ")}</p>}
          <h4>Conexões nesta página</h4>
          {adjacent.length ? <ul>{adjacent.map((edge, index) => {
            const other = edge.left === detail.id ? edge.right : edge.left;
            return <li key={index}><button onClick={() => void open(other)}>{nodes[indices.get(other)!].excerpt}</button> {reason(edge)}</li>;
          })}</ul> : <p>Sem conexões nesta página.</p>}
          <button onClick={resetView}>Voltar à visão geral</button>
        </aside>
      )}
    </div>
  );
}
