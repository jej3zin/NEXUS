import { invoke } from "@tauri-apps/api/core";
import { useEffect, useState } from "react";

type Session = {
  managed: boolean;
  autostart?: "on" | "off" | "foreign";
  can_configure?: boolean;
  recoveries?: number;
};

export function FoundationSessionPanel() {
  const [session, setSession] = useState<Session>();
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    void invoke<Session>("foundation_session", { action: "status" })
      .then(result => { if (active) setSession(result); })
      .catch(() => { if (active) setStatus("Supervisor indisponível."); });
    return () => { active = false; };
  }, []);

  async function request(action: "restart" | "autostart-on" | "autostart-off" | "status") {
    if (action === "restart" && !window.confirm("Reiniciar o NEXUS e o backend local agora? Salve as edições abertas antes de continuar.")) return;
    setBusy(true);
    setStatus("");
    try {
      const result = await invoke<Session>("foundation_session", { action });
      setSession(result);
      if (action === "restart" && result.managed) setStatus("Reinício solicitado ao supervisor.");
    } catch {
      setStatus("O supervisor não confirmou a operação. Atualize o estado da sessão.");
    } finally {
      setBusy(false);
    }
  }

  return <section><h2>Sessão do Foundation</h2>
    <button disabled={busy} onClick={() => void request("status")}>Atualizar estado da sessão</button>
    {session?.managed === false && <p>Abra o NEXUS pelo atalho Foundation ou pelo launcher para gerenciar a sessão.</p>}
    {session?.managed && <>
      <p>Recuperações automáticas do backend nesta sessão: {session.recoveries}/2.</p>
      {session.autostart === "foreign" ? <p>O arquivo de início automático pertence a outra configuração.</p> :
        <label><input type="checkbox" checked={session.autostart === "on"} disabled={busy || !session.can_configure}
          onChange={event => void request(event.target.checked ? "autostart-on" : "autostart-off")}/> Iniciar no login gráfico</label>}
      <button disabled={busy} onClick={() => void request("restart")}>Reiniciar front e back</button>
    </>}
    {status && <p role="status">{status}</p>}
  </section>;
}
