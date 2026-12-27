import { SpectralFigure } from "./SpectralViews";
import { notify } from "./notifications";
import { useRef, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { DotPermissionsPanel } from "./DotPermissionsPanel";

type AuditEvent = { id: number; timestamp: string; action: string; decision: string };
type Filters = { decision: string; auditAction: string };
type PolicyDecision = "allow" | "deny" | "approval_required";
type PolicySnapshot = {
  stopped: boolean;
  default: "deny";
  actions: { action: string; configured: PolicyDecision; effective: PolicyDecision }[];
};
const policyLabels: Record<PolicyDecision, string> = {
  allow: "Permitida", deny: "Negada", approval_required: "Exige aprovação",
};
const pageSize = 100;

export function GuardianPanel() {
  const [stopped, setStopped] = useState<boolean | null>(null);
  const [persistenceUnconfirmed, setPersistenceUnconfirmed] = useState(false);
  const [audit, setAudit] = useState<AuditEvent[]>([]);
  const [next, setNext] = useState<number>();
  const [filters, setFilters] = useState<Filters>({ decision: "", auditAction: "" });
  const [applied, setApplied] = useState<Filters>(filters);
  const [error, setError] = useState("");
  const [policy, setPolicy] = useState<PolicySnapshot>();
  const [policyBusy, setPolicyBusy] = useState(false);
  const [policyError, setPolicyError] = useState("");
  const policyRequest = useRef(0);
  const [busy, setBusy] = useState(false);

  async function readAudit(filter: Filters, beforeId?: number) {
    const events = await invoke<AuditEvent[]>("backend_guardian", {
      action: "audit", decision: filter.decision || null,
      auditAction: filter.auditAction.trim() || null, beforeId,
    });
    setAudit(previous => beforeId === undefined ? events : [...previous, ...events]);
    setNext(events.length === pageSize ? events.at(-1)?.id : undefined);
  }

  async function readPolicy() {
    const request = ++policyRequest.current;
    setPolicyBusy(true);
    setPolicyError("");
    setPolicy(undefined);
    try {
      const result = await invoke<PolicySnapshot>("backend_guardian", { action: "policy" });
      if (request === policyRequest.current) setPolicy(result);
    } catch {
      if (request === policyRequest.current) setPolicyError("Não foi possível consultar a política do Guardian.");
    } finally {
      if (request === policyRequest.current) setPolicyBusy(false);
    }
  }

  async function update(action: "status" | "stop" | "resume") {
    policyRequest.current++;
    setPolicyBusy(false);
    setPolicy(undefined);
    setPolicyError("");
    setBusy(true);
    setError("");
    try {
      const status = await invoke<{ stopped: boolean; persistenceUnconfirmed?: boolean }>("backend_guardian", { action });
      setStopped(status.stopped);
      if (action === "stop" && status.stopped) {
        notify("warning", "Guardian bloqueado", "Operações protegidas foram bloqueadas nesta sessão.", { source: "guardian", critical: true });
      }
      if (action === "resume" && !status.stopped) {
        notify("success", "Guardian retomado", "Operações permitidas foram retomadas.", { source: "guardian" });
      }
      if (action === "stop") setPersistenceUnconfirmed(status.persistenceUnconfirmed === true);
      if (!status.stopped) setPersistenceUnconfirmed(false);
    } catch {
      setStopped(null);
      setError("Não foi possível confirmar o estado do Guardian.");
      setBusy(false);
      return;
    }
    try {
      await readAudit(filters);
      setApplied(filters);
    } catch {
      setAudit([]);
      setNext(undefined);
      setError("Não foi possível carregar a auditoria do Guardian.");
    } finally {
      setBusy(false);
    }
  }

  async function loadOlder() {
    if (next === undefined) return;
    setBusy(true);
    setError("");
    try {
      await readAudit(applied, next);
    } catch {
      setError("Não foi possível carregar os eventos anteriores.");
    } finally {
      setBusy(false);
    }
  }

  return <><section className="spectral-overview">
    <SpectralFigure kind="shield" state={stopped === null ? "unknown" : stopped ? "stopped" : "active"}/>
    <div><h2>Escudo Espectral</h2>
    <p role="status">{stopped === null ? "Não verificado" : stopped ? "Bloqueado" : "Ativo"}</p>
    <button disabled={busy} onClick={() => void update("status")}>Atualizar</button>
    <button disabled={busy} onClick={() => void update("stop")}>Bloquear operações</button>
    <button disabled={busy || stopped !== true} onClick={() => {
      if (window.confirm("Retomar operações permitidas?")) void update("resume");
    }}>Retomar</button>
    {persistenceUnconfirmed && <p role="alert">
      O Guardian confirmou o bloqueio nesta sessão. A gravação falhou e o bloqueio após reiniciar é incerto.
      Use Bloquear operações para tentar gravar novamente.
    </p>}
    {error && <p role="alert">{error}</p>}
    </div></section><section>
    <details>
      <summary>Política de permissões</summary>
      <button disabled={busy || policyBusy} onClick={() => void readPolicy()}>
        {policyBusy ? "Consultando…" : "Consultar política"}
      </button>
      {policyError && <p role="alert">{policyError}</p>}
      {policy && <>
        <p>Estado na consulta: {policy.stopped ? "bloqueado" : "ativo"}.
          Regra para ações desconhecidas: {policyLabels[policy.default]}.</p>
        <table>
          <thead><tr><th scope="col">Ação</th><th scope="col">Política</th><th scope="col">Na consulta</th></tr></thead>
          <tbody>{policy.actions.map(rule => <tr key={rule.action}>
            <th scope="row"><code>{rule.action}</code></th>
            <td>{policyLabels[rule.configured]}</td><td>{policyLabels[rule.effective]}</td>
          </tr>)}</tbody>
        </table>
      </>}
    </details>
    <DotPermissionsPanel key={String(stopped)}/>
    <h3>Auditoria recente</h3>
    <label>Decisão <select value={filters.decision}
      onChange={event => setFilters({ ...filters, decision: event.target.value })}>
      <option value="">Todas</option>
      <option value="allow">Permitida</option>
      <option value="deny">Negada</option>
      <option value="approval_required">Exige aprovação</option>
      <option value="approved">Aprovada</option>
    </select></label>
    <label>Ação exata <input maxLength={80} value={filters.auditAction}
      onChange={event => setFilters({ ...filters, auditAction: event.target.value })}/></label>
    <button disabled={busy} onClick={() => void update("status")}>Aplicar filtros</button>
    {audit.map(event => <p key={event.id}>{event.timestamp} — {event.action}: {event.decision}</p>)}
    {next !== undefined &&
      <button disabled={busy} onClick={() => void loadOlder()}>Carregar eventos anteriores</button>}
  </section></>;
}
