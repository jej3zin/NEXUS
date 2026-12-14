import {useEffect, useState} from "react";
import {invoke} from "@tauri-apps/api/core";
import {parseUpdateStatus, observationLabel} from "./localUpdateStatus";

export function LocalUpdateStatusPanel({visible}: {visible: boolean}) {
  const [report, setReport] =
    useState<ReturnType<typeof parseUpdateStatus> | null>(null);

  useEffect(() => {
    if (!visible) return;
    let alive = true, busy = false;

    async function poll() {
      if (!alive || busy || document.hidden) return;
      busy = true;
      try {
        const data = parseUpdateStatus(await invoke("backend_update_status"));
        if (alive && !document.hidden) setReport(data);
      } catch {
        if (alive) setReport(null);
      } finally {
        busy = false;
      }
    }

    void poll();
    const timer = window.setInterval(poll, 30000);
    document.addEventListener("visibilitychange", poll);
    return () => {
      alive = false;
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", poll);
    };
  }, [visible]);

  return <section aria-label="Descoberta Local CI">
    <h2>Descoberta Local CI</h2>
    {!report && <p role="status">Monitor indisponível.</p>}
    {report && Object.entries(report).map(([key, row]) =>
      <article className="timeline-record" key={key}>
        <h3>{key === "local" ? "Monitor local" : "Monitor remoto"}</h3>
        <p role="status">{observationLabel(row)}</p>
        {!row.stale && row.state === "review_required" &&
          <><p>Base: <code>{row.base_sha}</code></p>
          <p>Candidata: <code>{row.head_sha}</code></p></>}
      </article>
    )}
    <p>Somente leitura. Não confirma testes, aprovação ou instalação.</p>
  </section>;
}
