import { invoke } from "@tauri-apps/api/core";
import { useState } from "react";

const states = {
  existing: "Provedor do Foundation", configured: "Configurado", review_required: "Requer revisão do catálogo",
  unconfigured: "Configuração local pendente", unregistered: "Ausente do catálogo",
};
const names = {ollama: "Ollama", "llama-cpp": "llama.cpp", localai: "LocalAI"};
type Provider = keyof typeof names;
type Adapter = { provider: Provider; operation: "models.list"; state: keyof typeof states };

export function ProviderAdaptersPanel() {
  const [items, setItems] = useState<Adapter[]>();
  const [result, setResult] = useState<{provider: Provider; models: string[]}>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function load(provider?: Provider) {
    setBusy(true);
    setError("");
    setResult(undefined);
    try {
      if (provider) {
        const data = await invoke<{version:number; provider:Provider; models:string[]}>("backend_model_router", {
          action: "adapter-models", payload: {provider, confirmed: true},
        });
        if (data.version !== 1 || data.provider !== provider) throw new Error();
        setResult(data);
      } else {
        setItems(undefined);
        const data = await invoke<{version:number; items:Adapter[]}>("backend_model_router", {action:"adapters", payload:{}});
        if (data.version !== 1) throw new Error();
        setItems(data.items);
      }
    } catch (cause) {
      const message = String(cause);
      setError(message.includes("403") ? "A permissão foi negada ou a revisão do provedor mudou."
        : message.includes("502") ? "O provedor retornou um catálogo incompatível." : "Serviço local indisponível.");
    } finally {
      setBusy(false);
    }
  }

  return <section><h2>Adaptadores de modelos locais</h2>
    <button disabled={busy} onClick={() => void load()}>Consultar configuração</button>
    {items && <ul>{items.map(item => <li key={item.provider}>{names[item.provider]} · {states[item.state]}{" "}
      {(item.state === "configured" || item.state === "existing") && <button disabled={busy}
        onClick={() => void load(item.provider)}>Consultar modelos de {names[item.provider]}</button>}
    </li>)}</ul>}
    {result && <div><h3>{names[result.provider]}</h3>
      {result.models.length ? <ul>{result.models.map(model => <li key={model}>{model}</li>)}</ul>
        : <p>Nenhum modelo informado.</p>}
    </div>}
    {error && <p role="alert">{error}</p>}
  </section>;
}
