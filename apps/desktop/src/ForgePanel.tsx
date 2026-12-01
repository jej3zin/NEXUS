import {useEffect, useRef, useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {SpectralOverview} from "./SpectralViews";

type Monitor = {state: string; checked_at?: string; stale?: boolean; base_sha?: string; head_sha?: string; dirty?: boolean};
type Diagnostics = {tools: {bwrap: boolean}; data: {database: boolean}};
type JournalEntry = {id: number; timestamp: string; actor: string; event: string; head_sha: string};
const states: Record<string, string> = {
  up_to_date: "Atualizado", review_required: "Revisão necessária", blocked: "Bloqueado",
  disabled: "Desativado", manual_required: "Ação manual necessária", network_denied: "Rede negada",
  unavailable: "Indisponível", invalid: "Relatório inválido",
};

export function ForgePanel({visible, status, available, events, context}: {
  visible: boolean; status: string; available: boolean; events: JournalEntry[]; context?: {sha: string};
}) {
  const [diagnostics, setDiagnostics] = useState<Diagnostics>();
  const [report, setReport] = useState<{local: Monitor; remote: Monitor}>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [probe, setProbe] = useState<boolean>();
  const [revision, setRevision] = useState("");
  const [filter, setFilter] = useState("");
  const pending = useRef(false);

  async function refresh() {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setError("");
    try {
      const [monitor, system] = await Promise.allSettled([
        invoke<{local: Monitor; remote: Monitor}>("backend_update_status"),
        invoke<Diagnostics>("backend_linux_diagnostics"),
      ]);
      setDiagnostics(system.status === "fulfilled" ? system.value : undefined);
      if (monitor.status === "fulfilled") setReport(monitor.value);
      else throw monitor.reason;
    } catch {
      setReport(undefined);
      setError("Não foi possível consultar o monitor local.");
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }

  async function testIsolation() {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setError("");
    setProbe(undefined);
    try {
      const result = await invoke<{available: boolean}>("backend_update_status", {probe: true});
      setProbe(result.available);
    } catch {
      setError("Não foi possível executar o diagnóstico fixo de isolamento.");
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }

  useEffect(() => {if (visible) void refresh();}, [visible]);
  useEffect(() => {if (context) {setRevision(context.sha); setFilter("");}}, [context]);
  const local = report?.local;
  const filtered = events.filter(event => (!filter || event.event === filter) && (!revision || event.head_sha === revision));

  return <>
    <SpectralOverview kind="forge" title="Câmara de Experimentação">
      <dl className="spectral-metrics">
        <div><dt>Ambiente operacional</dt><dd>{status}</dd></div>
        <div><dt>Monitor de alterações</dt><dd>{local ? states[local.state] ?? local.state : "Indisponível"}
          {local?.stale && " · verificação desatualizada"}</dd>
          {local?.checked_at && <dd>{new Date(local.checked_at).toLocaleString("pt-BR")}</dd>}</div>
        <div><dt>Ambiente experimental</dt><dd>Isolamento ainda sem evidência nesta instalação.</dd>
          {diagnostics && <dd>Bubblewrap · {diagnostics.tools.bwrap ? "Encontrado" : "Indisponível"}</dd>}
        </div>
      </dl>
      <button type="button" disabled={busy} onClick={() => void refresh()}>Atualizar estado do monitor</button>
      <button type="button" disabled={busy} onClick={() => void testIsolation()}>Testar Bubblewrap local</button>
      {probe !== undefined && <p role="status">{probe ?
        "O diagnóstico fixo do Bubblewrap passou. A validação de candidatos exige evidência separada." :
        "Bubblewrap indisponível ou bloqueado neste ambiente."}</p>}
      {error && <p role="alert">{error}</p>}
      {local?.base_sha && <p>Base · <code>{local.base_sha}</code></p>}
      {local?.head_sha && <p>Revisão observada · <code>{local.head_sha}</code></p>}
      {local?.dirty && <p>O monitor encontrou alterações locais.</p>}
    </SpectralOverview>
    <section>
      <h2>Registro de atualizações</h2>
      <label>Evento <select value={filter} onChange={event => setFilter(event.target.value)}>
        <option value="">Todos</option>
        {[...new Set(events.map(event => event.event))].map(event => <option key={event}>{event}</option>)}
      </select></label>
      {revision && <p>Revisão · <code>{revision}</code>{" "}
        <button type="button" onClick={() => setRevision("")}>Mostrar todas as revisões</button>
      </p>}
      {!available && <p role="status">Registro local indisponível.</p>}
      {available && !filtered.length && <p>Nenhum registro para este filtro.</p>}
      {filtered.map(event => <details key={event.id} className="timeline-record" data-category="update">
        <summary><time dateTime={event.timestamp}>{new Date(event.timestamp).toLocaleString("pt-BR")}</time>{" · "}{event.event}</summary>
        <p>{event.actor === "user" ? "Usuário" : "NEXUS"} · <code>{event.head_sha}</code></p>
      </details>)}
    </section>
  </>;
}
