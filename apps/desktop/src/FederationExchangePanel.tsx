import { useRef, useState } from "react";
import { useLocalCollection } from "./localCollection";

type Exchange = {
  version: 1;
  id: string;
  kind: "proposta" | "resultado";
  title: string;
  text: string;
  author: string;
};

function isExchange(value: unknown): value is Exchange {
  if (!value || typeof value !== "object" || Array.isArray(value)) return false;
  const { version, id, kind, title, text, author } = value as Partial<Exchange>;
  return Object.keys(value).length === 6 && version === 1 &&
    typeof id === "string" && /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(id) &&
    (kind === "proposta" || kind === "resultado") &&
    typeof title === "string" && title.trim().length > 0 && title.length <= 100 &&
    typeof author === "string" && author.trim().length > 0 && author.length <= 80 &&
    typeof text === "string" && text.trim().length > 0 && text.length <= 4000;
}

const emptyDraft = { title: "", text: "", author: "", kind: "proposta" as Exchange["kind"] };

function ExchangeContent({ exchange }: { exchange: Exchange }) {
  return <>
    <strong>{exchange.title}</strong>
    <p>{exchange.kind === "proposta" ? "Proposta" : "Resultado"} · Origem declarada: {exchange.author}</p>
    <pre>{exchange.text}</pre>
  </>;
}

export function FederationExchangePanel() {
  const { items, save, refresh, conflict, error, saving } =
    useLocalCollection("nexus.federation.inbox.v1", 30, isExchange);
  const [draft, setDraft] = useState(emptyDraft);
  const [prepared, setPrepared] = useState<Exchange>();
  const [preview, setPreview] = useState<Exchange>();
  const [status, setStatus] = useState("");
  const [reading, setReading] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const duplicate = preview && items.some(item => item.id === preview.id);

  async function readFile(file: File) {
    setPreview(undefined);
    setStatus("");
    setReading(true);
    try {
      if (file.size > 32_768 || !/\.json$/i.test(file.name)) throw new Error("Selecione um JSON UTF-8 de até 32 KiB.");
      const data: unknown = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer()));
      if (!isExchange(data)) throw new Error("O arquivo não corresponde ao formato de intercâmbio NEXUS v1.");
      setPreview(data);
    } catch (failure) {
      setStatus(failure instanceof SyntaxError || failure instanceof TypeError
        ? "Arquivo JSON inválido ou fora do formato UTF-8."
        : failure instanceof Error ? failure.message : "Não foi possível ler o pacote.");
    } finally {
      setReading(false);
    }
  }

  function exportPrepared(exchange: Exchange) {
    const file = new Blob([JSON.stringify(exchange, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(file);
    const link = document.createElement("a");
    link.href = url;
    link.download = `nexus-intercambio-${exchange.id}.json`;
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 30_000);
  }

  async function acceptPreview() {
    if (!preview || duplicate) return;
    if (await save([preview, ...items])) {
      setPreview(undefined);
      setStatus("Pacote salvo na caixa local.");
    }
  }

  return <section>
    <h2>Intercâmbio de colaboração</h2>
    <details>
      <summary>Preparar pacote</summary>
      <form onSubmit={event => {
        event.preventDefault();
        const exchange: Exchange = {
          version: 1, id: crypto.randomUUID(), kind: draft.kind,
          title: draft.title.trim(), author: draft.author.trim(), text: draft.text.trim(),
        };
        if (isExchange(exchange)) setPrepared(exchange);
      }} onChange={() => setPrepared(undefined)}>
        <label>Tipo <select value={draft.kind} onChange={event =>
          setDraft({ ...draft, kind: event.target.value as Exchange["kind"] })}>
          <option value="proposta">Proposta</option><option value="resultado">Resultado</option>
        </select></label>
        <label>Título do pacote <input required maxLength={100} value={draft.title}
          onChange={event => setDraft({ ...draft, title: event.target.value })}/></label>
        <label>Origem declarada <input required maxLength={80} value={draft.author}
          onChange={event => setDraft({ ...draft, author: event.target.value })}/></label>
        <label>Texto do pacote <textarea required maxLength={4000} value={draft.text}
          onChange={event => setDraft({ ...draft, text: event.target.value })}/></label>
        <button disabled={!draft.title.trim() || !draft.author.trim() || !draft.text.trim()}>Revisar pacote</button>
      </form>
      {prepared && <div>
        <ExchangeContent exchange={prepared}/>
        <button onClick={() => exportPrepared(prepared)}>Baixar pacote JSON</button>
      </div>}
    </details>
    <input ref={fileInput} type="file" hidden accept=".json,application/json" onChange={event => {
      const file = event.target.files?.[0];
      event.target.value = "";
      if (file) void readFile(file);
    }}/>
    <button disabled={saving || reading} onClick={() => fileInput.current?.click()}>Abrir pacote JSON</button>
    {preview && <div>
      <h3>Revisar pacote recebido</h3>
      <ExchangeContent exchange={preview}/>
      <p>A origem informada no arquivo ainda não foi verificada.</p>
      {duplicate && <p role="status">Já existe um pacote com este identificador.</p>}
      <button disabled={saving || Boolean(duplicate)} onClick={() => void acceptPreview()}>Salvar na caixa local</button>
      <button disabled={saving} onClick={() => setPreview(undefined)}>Cancelar importação</button>
    </div>}
    {status && <p role="status">{status}</p>}
    {conflict && <button disabled={saving} onClick={() => refresh()}>Carregar caixa atual</button>}
    {error && <p role="alert">{error}</p>}
    {items.length > 0 && <details>
      <summary>Caixa local ({items.length})</summary>
      <ul>{items.map(exchange => <li key={exchange.id}>
        <ExchangeContent exchange={exchange}/>
        <button disabled={saving} onClick={() => void save(items.filter(item => item.id !== exchange.id))}>
          Remover da caixa
        </button>
      </li>)}</ul>
    </details>}
  </section>;
}
