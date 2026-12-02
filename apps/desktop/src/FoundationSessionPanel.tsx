import { invoke } from "@tauri-apps/api/core";
import { useEffect, useState } from "react";

export function FoundationSessionPanel() {
  const [managed, setManaged] = useState<boolean | null>(null);
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let active = true;
    void invoke<boolean>("foundation_session", { restart: false })
      .then(result => { if (active) setManaged(result); })
      .catch(() => { if (active) setManaged(false); });
    return () => { active = false; };
  }, []);

  async function restart() {
    if (!window.confirm("Reiniciar o NEXUS e o backend local agora? Salve as edições abertas antes de continuar.")) return;
    setBusy(true);
    try {
      if (!await invoke<boolean>("foundation_session", { restart: true })) {
        setManaged(false);
        throw new Error();
      }
      setStatus("Reinício solicitado ao supervisor.");
    } catch {
      setStatus("Supervisor indisponível.");
    } finally {
      setBusy(false);
    }
  }

  return <section><h2>Sessão do Foundation</h2>
    {managed === false && <p>Abra o NEXUS pelo atalho Foundation ou pelo launcher para gerenciar a sessão.</p>}
    {managed === true && <button disabled={busy} onClick={() => void restart()}>Reiniciar front e back</button>}
    {status && <p role="status">{status}</p>}
  </section>;
}
