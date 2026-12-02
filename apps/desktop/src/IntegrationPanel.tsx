import {useRef, useState} from "react";
import {invoke} from "@tauri-apps/api/core";

type Integration = {id: string; version: string; protocol: string; enabled: boolean};
type Preview = {destination: string; method: string; authenticated: boolean};

export function IntegrationPanel() {
  const [items, setItems] = useState<Integration[]>([]);
  const [query, setQuery] = useState("");
  const [result, setResult] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState<Preview>();
  const pending = useRef(false);

  async function run(action: string, enabled = false) {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setResult("");
    setError("");
    try {
      if (action === "github-preview") {
        setPreview(await invoke<Preview>("backend_integrations", {action, enabled, query: ""}));
        return;
      }
      if (action !== "list") {
        const expectedAuthenticated = action === "github" ? preview?.authenticated : undefined;
        if (action === "github") setPreview(undefined);
        const data = await invoke("backend_integrations", {
          action, enabled, query: action === "invoke" ? query : "", expectedAuthenticated,
        });
        if (action === "invoke" || action === "github") setResult(JSON.stringify(data, null, 2));
      }
      setItems(await invoke<Integration[]>("backend_integrations", {action: "list", enabled: false, query: ""}));
    } catch {
      setError("Integração indisponível ou não autorizada. Revise a política do Guardian e confira a configuração.");
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }

  return <section>
    <h2>Integrações</h2>
    <button disabled={busy} onClick={() => void run("list")}>Atualizar plugins</button>
    {items.map(item => <article key={item.id}>
      <p>{item.id} · {item.version} · {item.protocol} · {item.enabled ? "Ativo" : "Desativado"}</p>
      {item.id === "memory-search" && <button disabled={busy} onClick={() => {
        if (item.enabled || window.confirm("Ativar pesquisa local de memória?")) void run("toggle", !item.enabled);
      }}>{item.enabled ? "Desativar" : "Ativar"}</button>}
    </article>)}
    <label>Consulta local <input value={query} maxLength={200} onChange={event => setQuery(event.target.value)}/></label>
    <button disabled={busy || !query.trim() || !items.some(item => item.id === "memory-search" && item.enabled)}
      onClick={() => void run("invoke")}>Pesquisar com plugin</button>
    <h3>Prisma de Privacidade</h3>
    <button type="button" disabled={busy || !!preview} onClick={() => void run("github-preview")}>Revisar consulta GitHub</button>
    {preview && <div className="timeline-record">
      <dl>
        <dt>Destino</dt><dd><code>{preview.destination}</code></dd>
        <dt>Método</dt><dd>{preview.method}</dd>
        <dt>Dados do NEXUS</dt><dd>Memórias, anexos e texto da busca local ficam neste computador.</dd>
        <dt>Credencial</dt><dd>{preview.authenticated ? "A credencial configurada será enviada ao destino HTTPS." : "Consulta sem credencial."}</dd>
      </dl>
      <button type="button" disabled={busy} onClick={() => void run("github", true)}>Autorizar uma consulta</button>
      <button type="button" disabled={busy} onClick={() => setPreview(undefined)}>Recusar consulta</button>
    </div>}
    {error && <p role="alert">{error}</p>}
    {result && <pre style={{whiteSpace: "pre-wrap", overflowWrap: "anywhere"}}>{result}</pre>}
  </section>;
}
