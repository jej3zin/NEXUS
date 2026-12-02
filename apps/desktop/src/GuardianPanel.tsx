import {useEffect, useRef, useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {SpectralFigure} from "./SpectralViews";
import {notify} from "./notifications";

type Decision = "allow" | "deny" | "approval_required";
type Audit = {id: number; timestamp: string; action: string; decision: Decision};
type Overview = {stopped: boolean; permissions: {action: string; decision: Decision}[]};
const labels: Record<Decision, string> = {
  allow: "Permitida", deny: "Bloqueada", approval_required: "Exige aprovação",
};

export function GuardianPanel({visible}: {visible: boolean}) {
  const [overview, setOverview] = useState<Overview>();
  const [audit, setAudit] = useState<Audit[]>([]);
  const [decision, setDecision] = useState("");
  const [search, setSearch] = useState("");
  const [errors, setErrors] = useState<string[]>([]);
  const [recovery, setRecovery] = useState<boolean>();
  const [busy, setBusy] = useState(false);
  const running = useRef(false);

  async function run(action: "status" | "stop" | "resume") {
    if (running.current) return;
    running.current = true;
    setBusy(true);
    setRecovery(undefined);
    const errors: string[] = [];
    try {
      if (action !== "status") {
        const status = await invoke<{stopped: boolean}>("backend_guardian", {action});
        setOverview(previous => previous && {...previous, stopped: status.stopped, permissions: []});
        if (action === "stop" && status.stopped) {
          notify("warning", "Guardian bloqueado", "Operações protegidas foram bloqueadas.", {source: "guardian", critical: true});
        }
        if (action === "resume" && !status.stopped) {
          notify("success", "Guardian retomado", "Operações permitidas foram retomadas.", {source: "guardian"});
        }
      }
    } catch {
      errors.push("Não foi possível confirmar a alteração do Guardian.");
    }
    try {
      setOverview(await invoke<Overview>("backend_guardian", {action: "overview"}));
    } catch {
      setOverview(undefined);
      errors.push("Política efetiva indisponível.");
    }
    try {
      setAudit(await invoke<Audit[]>("backend_guardian", {action: "audit"}));
    } catch {
      setAudit([]);
      errors.push("Auditoria local indisponível.");
    } finally {
      setErrors(errors);
      running.current = false;
      setBusy(false);
    }
  }

  async function diagnose() {
    if (running.current) return;
    running.current = true;
    setBusy(true);
    setErrors([]);
    setRecovery(undefined);
    try {
      const result = await invoke<{database_compatible: boolean; stopped: boolean}>("backend_guardian", {action: "recovery"});
      setRecovery(result.database_compatible && result.stopped);
    } catch {
      setErrors(["Diagnóstico de recuperação indisponível."]);
    } finally {
      running.current = false;
      setBusy(false);
    }
  }

  useEffect(() => {if (visible) void run("status");}, [visible]);
  const stopped = overview?.stopped;
  const network = overview?.permissions.find(permission => permission.action === "network.external")?.decision;
  const visibleAudit = audit.filter(record => (!decision || record.decision === decision)
    && record.action.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase()));

  return <>
    <section className="spectral-overview">
      <SpectralFigure kind="shield" state={stopped === undefined ? "unknown" : stopped ? "stopped" : "active"}/>
      <div>
        <h2>Escudo Espectral</h2>
        <p role="status">{stopped === undefined ? "Não verificado" : stopped ? "Protocolo Eclipse ativo · operações protegidas bloqueadas" : "Guardian ativo"}</p>
        <p>Acesso externo · {network ? labels[network] : "Indisponível"}</p>
        <button disabled={busy} onClick={() => void run("status")}>Atualizar</button>
        <button disabled={busy || stopped === true} onClick={() => void run("stop")}>Acionar Protocolo Eclipse</button>
        {stopped && <button disabled={busy} onClick={() => void diagnose()}>Diagnosticar recuperação</button>}
        {recovery !== undefined && <p role="status">{recovery ?
          "Banco compatível. Revise a auditoria antes de retomar." : "Recuperação bloqueada pelo diagnóstico."}</p>}
        <button disabled={busy || stopped !== true || recovery !== true} onClick={() => {
          if (window.confirm("Retomar operações permitidas?")) void run("resume");
        }}>Retomar</button>
        {errors.length > 0 && <p role="alert">{errors.join(" ")}</p>}
      </div>
    </section>
    <section>
      <h2>Permissões efetivas</h2>
      {overview && <details>
        <summary>Consultar ações e decisões</summary>
        <ul>{overview.permissions.map(permission => <li key={permission.action}>
          <code>{permission.action}</code> · {labels[permission.decision]}
        </li>)}</ul>
      </details>}
    </section>
    <section>
      <h2>Auditoria recente</h2>
      <label>Ação <input type="search" value={search} onChange={event => setSearch(event.target.value)}/></label>
      <label>Decisão <select value={decision} onChange={event => setDecision(event.target.value)}>
        <option value="">Todas</option>
        {Object.entries(labels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
      </select></label>
      {!visibleAudit.length && <p>Nenhum registro disponível para os filtros selecionados.</p>}
      <ul>{visibleAudit.map(record => <li key={record.id}>
        <time dateTime={record.timestamp}>{new Date(record.timestamp).toLocaleString("pt-BR")}</time>
        {" · "}<code>{record.action}</code>{" · "}{labels[record.decision] ?? record.decision}
      </li>)}</ul>
    </section>
  </>;
}
