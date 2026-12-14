import { invoke } from "@tauri-apps/api/core";
import { useEffect, useMemo, useRef, useState } from "react";
import {buildLayout,provenance,type GraphNode,type GraphEdge} from "./memoryUniverse";
import "./memoryUniverse.css";

type Node = GraphNode;
type Edge = GraphEdge;
type Overview = { nodes: Node[]; edges: Edge[]; next_offset: number | null; partial_edges: boolean };
type Detail = { id: string; content: string; source: string; created_at: string; topics: string[]; pinned?:boolean;revision?:number;layer?:string;reviewed_origin?:boolean;review_reason?:string|null;reviewed_at?:string|null;declared_confidence?:number|null };

const relationNames: Record<string, string> = {
  supports: "Apoia", contradicts: "Contradiz", relates: "Relaciona-se", duplicates: "Duplica",
};
const pageSize = 30;
const emptyNodes:Node[]=[];
const emptyEdges:Edge[]=[];

function reason(edge: Edge) {
  return edge.kind === "topic" ? `Tema compartilhado: ${edge.reason}` : `Relação registrada: ${relationNames[edge.reason] ?? edge.reason}`;
}

export function MemoryGraph({ revision,onManage,visible=true }: { revision: number;onManage?:(id:string)=>void;visible?:boolean }) {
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
  const selectedId=useRef<string|undefined>(undefined);
  const lastFilter=useRef(filter);
  const lastOffset=useRef(offset);
  const viewportPosition=useRef({left:0,top:0});
  const drag=useRef<{id:number;x:number;y:number;left:number;top:number}|null>(null);

  useEffect(() => {
    if(!visible){selectedRequest.current++;setDetail(undefined);setGraph(undefined);return;}
    let active = true;
    const request=++selectedRequest.current;
    if(lastFilter.current!==filter||lastOffset.current!==offset){selectedId.current=undefined;viewportPosition.current={left:0,top:0};}
    lastFilter.current=filter;lastOffset.current=offset;
    setLoading(true);setDetail(undefined);
    setStatus("Carregando memórias…");
    void (async()=>{
     try{
      const result=await invoke<Overview>("backend_advanced_memory",{action:"graph-overview",item:"",payload:{query:filter,offset}});
      if(!active)return;
      setGraph(result);
      if(!result.nodes.length&&offset>0){setOffset(Math.max(0,offset-pageSize));return;}
      setStatus(result.nodes.length?"":"Nenhuma memória encontrada.");
      if(selectedId.current&&result.nodes.some(n=>n.id===selectedId.current)){
       const id=selectedId.current;
       try{const record=await invoke<Detail>("backend_advanced_memory",{action:"graph-detail",item:id,payload:{}});if(active&&selectedRequest.current===request)setDetail(record);}
       catch{if(active&&selectedRequest.current===request){selectedId.current=undefined;setDetail(undefined);setStatus("Memória selecionada não está mais disponível.");}}
      }else if(selectedRequest.current===request){selectedId.current=undefined;}
      requestAnimationFrame(()=>{if(active&&viewport.current)viewport.current.scrollTo(viewportPosition.current.left,viewportPosition.current.top);});
     }catch{if(active){setGraph(undefined);setDetail(undefined);setStatus("Grafo indisponível. Confira o Guardian.");}}
     finally{if(active)setLoading(false);}
    })();
    return()=>{active=false;selectedRequest.current++;};
  },[filter,offset,revision,refresh,visible]);

  useEffect(()=>{
   if(!visible)return;
   // Refresh external writes only when visible. No continuous animation or network.
   const refreshNow=()=>{if(!document.hidden)setRefresh(v=>v+1);};
   const timer=window.setInterval(refreshNow,30000);
   document.addEventListener("visibilitychange",refreshNow);
   return()=>{clearInterval(timer);document.removeEventListener("visibilitychange",refreshNow);};
  },[visible]);

  async function open(id: string) {
    selectedId.current=id;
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
    requestAnimationFrame(()=>{const el=viewport.current;if(el)el.scrollTo(Math.max(0,(el.scrollWidth-el.clientWidth)/2),Math.max(0,(el.scrollHeight-el.clientHeight)/2));});
    selectedId.current=undefined;
    selectedRequest.current += 1;
    setDetail(undefined);
    setStatus("");
  }

  const nodes = graph?.nodes ?? emptyNodes;
  const edges=graph?.edges??emptyEdges;
  const layout=useMemo(()=>buildLayout(nodes,edges),[nodes,edges]);
  const selected = detail?.id;
  const adjacent = (graph?.edges ?? []).filter(edge => edge.left === selected || edge.right === selected);
  const neighbors = new Set(adjacent.map(edge => edge.left === selected ? edge.right : edge.left));
  const spacing = 88 * zoom;
  const position = (id:string) => {const p=layout.points.get(id);return p?{x:p.x*zoom,y:p.y*zoom,radius:p.radius}:undefined;};
  const indices = new Map(nodes.map((node, index) => [node.id, index]));

  return (
    <div className="memory-graph">
      <div className="memory-graph-controls">
        <button aria-pressed={mode === "graph"} onClick={() => setMode("graph")}>Grafo</button>
        <button aria-pressed={mode === "list"} onClick={() => setMode("list")}>Lista</button>
      </div>
      <form onSubmit={event => { event.preventDefault(); setOffset(0); setFilter(query.trim()); setRefresh(value => value + 1); }}>
        <label>Buscar conteúdo, tema ou data (AAAA-MM-DD) <input value={query} maxLength={500} onChange={event => setQuery(event.target.value)}/></label>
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
              <p className="memory-graph-legend"><span>Relação registrada</span><span>Tema compartilhado</span></p><p className="universe-origin-legend">Círculo sólido: usuário · contorno duplo: aprendizado aprovado · tracejado: origem não classificada. Tamanho: relevância por uso, proteção e conexões, não confiança.</p>
              <div className="memory-graph-viewport universe-viewport" ref={viewport} tabIndex={0} aria-label="Área rolável do grafo" onScroll={e=>{viewportPosition.current={left:e.currentTarget.scrollLeft,top:e.currentTarget.scrollTop};}} onPointerDown={e=>{if(e.button!==0||(e.target as HTMLElement).closest("button"))return;const el=e.currentTarget;drag.current={id:e.pointerId,x:e.clientX,y:e.clientY,left:el.scrollLeft,top:el.scrollTop};el.setPointerCapture(e.pointerId);}} onPointerMove={e=>{const d=drag.current;if(!d||d.id!==e.pointerId)return;e.currentTarget.scrollLeft=d.left+d.x-e.clientX;e.currentTarget.scrollTop=d.top+d.y-e.clientY;}} onPointerUp={()=>{drag.current=null;}} onPointerCancel={()=>{drag.current=null;}}>
                <div className="memory-graph-stage" style={{ width: layout.width*zoom, height: layout.height*zoom }}>
                  {graph.edges.map((edge, index) => {
                    const left = position(edge.left);
                    const right = position(edge.right);
                    if(!left||!right)return null;
                    const dx = right.x - left.x;
                    const dy = right.y - left.y;
                    return <span key={index} title={reason(edge)} className={`memory-edge memory-edge--${edge.kind}`} aria-hidden="true"
                      style={{ left: left.x, top: left.y, width: Math.hypot(dx, dy), transform: `rotate(${Math.atan2(dy, dx)}rad)` }}/>;
                  })}
                  {nodes.map((node, index) => {
                    const point = position(node.id);if(!point)return null;
                    const source=provenance(node.source,node.reviewed_origin);const age=Date.now()-Date.parse(node.created_at??"");
                    return <button key={node.id} className="memory-node" aria-pressed={selected === node.id}
                      data-neighbor={neighbors.has(node.id)} data-source={source==="Usuário"?"user":source==="Aprendizado aprovado"?"learning":"unknown"} data-recent={age>=0&&age<60000} aria-label={node.excerpt+" · "+source} title={node.excerpt+" · "+source}
                      style={{ left: point.x, top: point.y,width:point.radius*2,height:point.radius*2 }} onClick={() => void open(node.id)}><span className="universe-node-number">{offset + index + 1}</span></button>;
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
          <p>Origem: {provenance(detail.source,detail.reviewed_origin)} ({detail.source}) · {new Date(detail.created_at).toLocaleString("pt-BR")}</p><p>Revisão: {detail.revision??"não registrada"} · {detail.pinned?"Protegida":"Sem proteção registrada"} · Camada: {detail.layer??"não classificada"}</p><p>Confiança declarada: {typeof detail.declared_confidence==="number"&&Number.isFinite(detail.declared_confidence)?detail.declared_confidence.toLocaleString("pt-BR",{style:"percent",maximumFractionDigits:1})+" (proposta aprovada; não é verificação factual)":"não informada neste registro."}</p>{detail.review_reason && <p>Justificativa da revisão · {detail.review_reason}</p>}{onManage&&<button onClick={()=>onManage(detail.id)}>Gerenciar memória selecionada</button>}
          {detail.topics.length > 0 && <p>Temas: {detail.topics.join(", ")}</p>}
          <h4>Conexões nesta página</h4>
          {adjacent.length ? <ul>{adjacent.map((edge, index) => {
            const other = edge.left === detail.id ? edge.right : edge.left;
            return <li key={index}><button onClick={() => void open(other)}>{nodes[indices.get(other)??-1]?.excerpt??"Memória relacionada"}</button> {reason(edge)}</li>;
          })}</ul> : <p>Sem conexões nesta página.</p>}
          <button onClick={resetView}>Voltar à visão geral</button>
        </aside>
      )}
    </div>
  );
}
