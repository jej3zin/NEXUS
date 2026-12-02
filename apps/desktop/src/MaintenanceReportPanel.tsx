import {invoke} from "@tauri-apps/api/core";
import {useEffect, useRef, useState} from "react";
import {notify} from "./notifications";

type Report = {
  session: string;
  checked_at: string;
  database: {status: string; schema: string; backup?: {volume_free_bytes: number; estimated_bytes: number}};
  backup: {filename: string; verified: boolean} | null;
  inventory: {kernel: {release: string; architecture: string}; tools: Record<string, boolean>} | null;
  update: {state: string; base?: string; candidate?: string};
  packages: {state: string; count?: number; packages?: {name: string; installed: string; candidate: string}[]};
};

const updateStates: Record<string, string> = {
  review_required: "Há uma atualização para revisar.", up_to_date: "O HEAD coincide com a referência local de origin/master.",
  dirty: "Revise as mudanças locais antes de atualizar.", changed: "A referência mudou após a coleta.",
  unexpected_origin: "A origem configurada difere do repositório oficial.", stale: "A medição de atualização expirou.",
  invalid: "O registro do monitor é inválido.", blocked: "O monitor bloqueou a atualização.",
  unverified: "A revisão de origem ou a ancestralidade não pôde ser confirmada.",
};

function findings(report: Report) {
  const entries: string[] = [];
  if (report.database.status !== "ok" || report.database.schema !== "ok") entries.push("Revisar integridade e compatibilidade do SQLite.");
  if (!report.inventory) entries.push("Conferir a disponibilidade do inventário Linux.");
  if (!report.backup?.verified) entries.push("Criar ou verificar uma cópia de recuperação.");
  const space = report.database.backup;
  if (!space) entries.push("Espaço para backup sem estimativa.");
  else if (space.volume_free_bytes < space.estimated_bytes) entries.push("Espaço livre insuficiente para uma cópia do banco.");
  if (report.update.state === "review_required") entries.push("Revisar a alteração do NEXUS antes de atualizar.");
  if (["invalid","unexpected_origin","changed","unverified","dirty","stale","blocked"].includes(report.update.state)) entries.push(updateStates[report.update.state]);
  if (report.packages.state === "cached" && report.packages.count) entries.push(`Revisar ${report.packages.count} atualização(ões) indicadas pelo cache do pacman.`);
  return entries;
}

export function MaintenanceReportPanel({visible}: {visible: boolean}) {
  const [report,setReport] = useState<Report>();
  const [error,setError] = useState("");
  const [busy,setBusy] = useState(false);
  const [intervalMinutes,setIntervalMinutes] = useState(5);
  const [session,setSession] = useState<string>();
  const [alert,setAlert] = useState(false);
  const generation = useRef(0);
  const pending = useRef(false);
  const previous = useRef("");

  function stop() {
    generation.current++;
    setSession(undefined);
    setBusy(false);
  }

  async function review(expected?: string, start = false) {
    if (pending.current || !visible || document.hidden) return;
    const id = generation.current;
    pending.current = true;
    setBusy(true);
    try {
      const data = await invoke<Report>("backend_maintenance_report", {session: expected ?? null});
      if (generation.current !== id) return;
      setReport(data);
      setError("");
      if (start) setSession(data.session);
      const changes = findings(data).join(" ");
      if (alert && (start || expected) && changes !== previous.current)
        notify(changes ? "warning" : "info","Manutenção local",changes || "As pendências da última consulta foram resolvidas.",{source:"maintenance"});
      previous.current = changes;
    } catch {
      if (generation.current === id) {
        setReport(undefined);
        setError("Consulta interrompida. Confira o backend e o Guardian antes de tentar novamente.");
        setSession(undefined);
      }
    } finally {
      pending.current = false;
      if (generation.current === id) setBusy(false);
    }
  }

  useEffect(() => {
    if (!visible) stop();
    function onVisibility() { if (document.hidden) stop(); }
    document.addEventListener("visibilitychange",onVisibility);
    return () => { generation.current++; document.removeEventListener("visibilitychange",onVisibility); };
  }, [visible]);

  useEffect(() => {
    if (!visible || !session) return;
    const timer = window.setInterval(() => void review(session), intervalMinutes * 60000);
    return () => window.clearInterval(timer);
  }, [session, intervalMinutes, visible, alert]);

  return <section aria-label="Relatório de manutenção">
    <h3>Relatório de manutenção</h3>
    <button disabled={busy || !!session} onClick={() => void review()}>Gerar relatório</button>
    <label>Intervalo <select value={intervalMinutes} onChange={e=>setIntervalMinutes(Number(e.target.value))}>
      <option value={5}>5 minutos</option><option value={15}>15 minutos</option><option value={60}>1 hora</option>
    </select></label>
    <label><input type="checkbox" checked={alert} onChange={e=>setAlert(e.target.checked)}/> Avisar na central quando o diagnóstico mudar</label>
    {session ? <button onClick={stop}>Pausar monitoramento</button> :
      <button disabled={busy} onClick={()=>{previous.current=""; void review(undefined,true);}}>Monitorar enquanto este painel estiver visível</button>}
    {busy && <p role="status">Consultando dados locais…</p>}
    {error && <p role="alert">{error}</p>}
    {report && <article><h4>Revisão de {new Date(report.checked_at).toLocaleString("pt-BR")}</h4>
      <p>{report.inventory ? [report.inventory.kernel.release,report.inventory.kernel.architecture,...Object.keys(report.inventory.tools).filter(k=>report.inventory?.tools[k])].join(" · ") : "Inventário Linux indisponível."}</p>
      <p>{report.backup ? `Backup ${report.backup.verified ? "verificado" : "a revisar"}: ${report.backup.filename}` : "Nenhum backup gerenciado encontrado."}</p>
      <p>{updateStates[report.update.state] ?? "Sem referência de atualização disponível para revisão."}</p>
      {report.update.candidate && <p>Base <code>{report.update.base}</code> · Origem local <code>{report.update.candidate}</code></p>}
      <p>{report.packages.state === "cached" ? `${report.packages.count} atualização(ões) segundo o cache local do pacman.` : "Consulta ao cache do pacman indisponível."}</p>
      {!!report.packages.packages?.length && <details><summary>Pacotes (até 25)</summary><ul>{report.packages.packages.map(p=><li key={p.name}>{p.name} · {p.installed} → {p.candidate}</li>)}</ul></details>}
      <ul>{findings(report).map(item=><li key={item}>{item}</li>)}</ul>
    </article>}
  </section>;
}
