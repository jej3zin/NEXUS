import { invoke } from "@tauri-apps/api/core";

function request<T>(args:{
 action:"catalog"|"history"|"review";
 technology?:string;
 before?:number;
 review?:Record<string,unknown>;
}):Promise<T>{
 if(args.action==="catalog"){
  return invoke<T>("backend_integrations",{
   action:"technologies",enabled:false,query:""
  });
 }
 if(args.action==="history"){
  return invoke<T>("backend_integrations",{
   action:"technology_history",enabled:false,
   query:JSON.stringify({
    technology:args.technology,before:args.before
   })
  });
 }
 return invoke<T>("backend_integrations",{
  action:"technology_review",enabled:true,
  query:JSON.stringify({
   ...args.review,technology:args.technology
  })
 });
}

import { useState } from "react";

const stateLabels = {
  candidate: "Candidato", in_review: "Em revisão", reviewed: "Revisão concluída", revoked: "Revogado",
};
const strategyLabels = {
  "reference-only": "Referência", "existing-provider": "Provedor existente",
  "optional-provider": "Provedor opcional", "optional-adapter": "Adaptador opcional",
};
type State = keyof typeof stateLabels;
type Decision = Exclude<State, "candidate">;
type Candidate = {
  id: string; name: string; repository: string; release: string; revision: string; scope: string;
  license_reported: string; license_evidence: { path: string; sha256: string }; related_prs: number[];
  strategy: keyof typeof strategyLabels; digest: string; last_event: number; review_state: State;
};
type ReviewEvent = {
  event: number; revision: string; digest: string; state: Decision; rationale: string; created_at: string;
};
type History = { items: ReviewEvent[]; next: number | null };

export function TechnologyRegistryPanel() {
  const [items, setItems] = useState<Candidate[]>();
  const [selectedId, setSelectedId] = useState("");
  const [filter, setFilter] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [status, setStatus] = useState("");
  const [rationale, setRationale] = useState("");
  const [history, setHistory] = useState<History>();

  const selected = items?.find(item => item.id === selectedId);
  const visible = items?.filter(item => item.name.toLocaleLowerCase().includes(filter.trim().toLocaleLowerCase()));

  function select(id: string) {
    setSelectedId(id);
    setHistory(undefined);
    setRationale("");
    setError("");
    setStatus("");
  }

  async function load() {
    setBusy(true);
    setError("");
    setStatus("");
    try {
      const result = await request<{schema_version: number; technologies: Candidate[]}>({action: "catalog"});
      if (result.schema_version !== 2 || !Array.isArray(result.technologies)) throw new Error("Invalid catalog");
      setItems(result.technologies);
      select(result.technologies.some(item => item.id === selectedId) ? selectedId : "");
    } catch {
      setItems(undefined);
      setError("Catálogo indisponível. Confira o backend e o Guardian.");
    } finally {
      setBusy(false);
    }
  }

  async function loadHistory(cursor?: number) {
    if (!selected) return;
    setBusy(true);
    setError("");
    try {
      const data = await request<History>({action: "history", technology: selected.id, before: cursor});
      setHistory(previous => ({items: cursor ? [...(previous?.items ?? []), ...data.items] : data.items, next: data.next}));
    } catch {
      setError("Não foi possível carregar o histórico.");
    } finally {
      setBusy(false);
    }
  }

  async function decide(state: Decision) {
    if (!selected || !rationale.trim() || busy) return;
    if (!window.confirm(`Registrar “${stateLabels[state]}” para ${selected.name} ${selected.release}?`)) return;
    setBusy(true);
    setError("");
    setStatus("");
    try {
      const result = await request<{event:number; state:Decision}>({
        action: "review", technology: selected.id, review: {digest: selected.digest, expected_event: selected.last_event,
          state, rationale: rationale.trim(), confirmed: true},
      });
      setItems(current => current?.map(item => item.id === selected.id
        ? {...item, review_state: result.state, last_event: result.event} : item));
      setHistory(undefined);
      setRationale("");
      setStatus("Decisão registrada para esta revisão.");
    } catch (cause) {
      setError(String(cause).includes("409") ? "O registro mudou. Atualize o catálogo antes de decidir."
        : "Não foi possível registrar a decisão.");
    } finally {
      setBusy(false);
    }
  }

  return <section><h2>Catálogo de tecnologias</h2>
    <button disabled={busy} onClick={() => void load()}>{items ? "Atualizar catálogo" : "Consultar catálogo"}</button>
    {items && <fieldset disabled={busy}><legend>{items.length} tecnologias</legend>
      <label>Buscar <input value={filter} maxLength={80} onChange={event => {setFilter(event.target.value); select("");}}/></label>
      <label>Tecnologia <select value={selectedId} onChange={event => select(event.target.value)}>
        <option value="">Selecione</option>
        {visible?.map(item => <option key={item.id} value={item.id}>{item.name} · {stateLabels[item.review_state]}</option>)}
      </select></label>
      {selected && <>
        <h3>{selected.name} · {selected.release}</h3><p>{selected.scope}</p>
        <dl>
          <dt>Estratégia</dt><dd>{strategyLabels[selected.strategy]}</dd>
          <dt>Repositório</dt><dd>{selected.repository}</dd>
          <dt>Commit de origem</dt><dd><code>{selected.revision}</code></dd>
          <dt>Licença declarada</dt><dd>{selected.license_reported}</dd>
          <dt>Arquivo de licença</dt><dd>{selected.license_evidence.path} · SHA-256 <code>{selected.license_evidence.sha256}</code></dd>
          <dt>PRs relacionadas</dt><dd>{selected.related_prs.map(n => "#" + n).join(", ")}</dd>
          <dt>Estado desta revisão</dt><dd>{stateLabels[selected.review_state]}</dd>
        </dl>
        <p>Inventário histórico: licenças e segurança não certificadas. As decisões ficam no histórico local. A instalação e a ativação exigem um fluxo próprio.</p>
        <label>Justificativa <textarea value={rationale} maxLength={500} onChange={event => setRationale(event.target.value)}/></label>
        {selected.review_state !== "in_review" && <button disabled={!rationale.trim()} onClick={() => void decide("in_review")}>Abrir revisão</button>}
        {selected.review_state === "in_review" && <button disabled={!rationale.trim()} onClick={() => void decide("reviewed")}>Concluir revisão</button>}
        {selected.review_state !== "revoked" && <button disabled={!rationale.trim()} onClick={() => void decide("revoked")}>Revogar</button>}
        <button onClick={() => void loadHistory()}>Consultar histórico</button>
        {history && (history.items.length ? <ol>{history.items.map(item => <li key={item.event}>
          <time dateTime={item.created_at}>{new Date(item.created_at).toLocaleString()}</time> · {stateLabels[item.state]} · <code>{item.revision.slice(0, 12)}</code>
          <p>{item.rationale}</p></li>)}</ol> : <p>Nenhuma decisão registrada.</p>)}
        {history?.next != null && <button onClick={() => void loadHistory(history.next!)}>Carregar decisões anteriores</button>}
      </>}
    </fieldset>}
    {error && <p role="alert">{error}</p>}
    {status && <p role="status">{status}</p>}
  </section>;
}
