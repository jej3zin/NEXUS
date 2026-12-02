import { useRef, useState } from "react";
import { useLocalCollection } from "./localCollection";

import { signExchange, verifySignedExchange, type Exchange } from "./federationSignature";

type ReceivedExchange = Exchange & { fingerprint?: string };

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

function isReceivedExchange(value: unknown): value is ReceivedExchange {
  if (!value || typeof value !== "object") return false;
  const { fingerprint, ...exchange } = value as ReceivedExchange;
  return isExchange(exchange) &&
    (fingerprint === undefined || (typeof fingerprint === "string" && /^[0-9a-f]{64}$/.test(fingerprint)));
}

const emptyDraft = { title: "", text: "", author: "", kind: "proposta" as Exchange["kind"] };

function ExchangeContent({ exchange }: { exchange: ReceivedExchange }) {
  return <>
    <strong>{exchange.title}</strong>
    <p>{exchange.kind === "proposta" ? "Proposta" : "Resultado"} · Origem declarada: {exchange.author}</p>
    {exchange.fingerprint && <p>Assinatura conferida · impressão digital da chave: <code>{exchange.fingerprint}</code></p>}
    <pre>{exchange.text}</pre>
  </>;
}

export function FederationExchangePanel() {
  const { items, save, refresh, conflict, error, saving } =
    useLocalCollection("nexus.federation.inbox.v1", 30, isReceivedExchange);
  const [draft, setDraft] = useState(emptyDraft);
  const [prepared, setPrepared] = useState<Exchange>();
  const [preview, setPreview] = useState<ReceivedExchange>();
  const [expectedKey, setExpectedKey] = useState("");
  const [signing, setSigning] = useState(false);
  const [signed, setSigned] = useState<Awaited<ReturnType<typeof signExchange>>>();
  const [signError, setSignError] = useState("");
  const [status, setStatus] = useState("");
  const [reading, setReading] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const duplicate = preview && items.some(item => item.id === preview.id);

  const expectedFingerprint = expectedKey.trim().replace(/[:\s]/g, "").toLowerCase();
  const comparing = Boolean(preview?.fingerprint && expectedKey.trim());
  const keyMatches = comparing && expectedFingerprint === preview?.fingerprint;
  const keyMismatch = comparing && !keyMatches;

  async function readFile(file: File) {
    setPreview(undefined);
    setExpectedKey("");
    setStatus("");
    setReading(true);
    try {
      if (file.size > 32_768 || !/\.json$/i.test(file.name)) throw new Error("Selecione um JSON UTF-8 de até 32 KiB.");
      const data: unknown = JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(await file.arrayBuffer()));
      const verified = await verifySignedExchange(data, isExchange);
      if (verified) setPreview({ ...verified.exchange, fingerprint: verified.fingerprint });
      else if (isExchange(data)) setPreview(data);
      else throw new Error("O arquivo não corresponde ao formato de intercâmbio NEXUS v1.");
    } catch (failure) {
      setStatus(failure instanceof SyntaxError || failure instanceof TypeError
        ? "Arquivo JSON inválido ou fora do formato UTF-8."
        : failure instanceof Error ? failure.message : "Não foi possível ler o pacote.");
    } finally {
      setReading(false);
    }
  }

  function exportPrepared(id: string, documentData: unknown) {
    const file = new Blob([JSON.stringify(documentData, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(file);
    const link = document.createElement("a");
    link.href = url;
    link.download = `nexus-intercambio-${id}.json`;
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 30_000);
  }

  async function prepareSignature(exchange: Exchange) {
    setSigning(true);
    setSigned(undefined);
    setSignError("");
    try {
      setSigned(await signExchange(exchange));
    } catch {
      setSignError("A assinatura local está indisponível neste WebView.");
    } finally {
      setSigning(false);
    }
  }

  async function acceptPreview() {
    if (!preview || duplicate || keyMismatch) return;
    if (await save([preview, ...items])) {
      setPreview(undefined);
      setStatus("Pacote salvo na caixa local.");
    }
  }

  return <section>
    <h2>Intercâmbio de colaboração</h2>
    <details>
      <summary>Preparar pacote</summary>
      <form inert={signing} onSubmit={event => {
        event.preventDefault();
        const exchange: Exchange = {
          version: 1, id: crypto.randomUUID(), kind: draft.kind,
          title: draft.title.trim(), author: draft.author.trim(), text: draft.text.trim(),
        };
        if (isExchange(exchange)) {
          setPrepared(exchange);
          setSigned(undefined);
          setSignError("");
        }
      }} onChange={() => { setPrepared(undefined); setSigned(undefined); setSignError(""); }}>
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
        <button disabled={signing} onClick={() => exportPrepared(prepared.id, prepared)}>Baixar pacote JSON</button>
        <button disabled={signing} onClick={() => void prepareSignature(prepared)}>Assinar com a chave desta sessão</button>
        {signError && <p role="alert">{signError}</p>}
        {signed && <div>
          <p>Impressão digital da chave desta sessão: <code>{signed.fingerprint}</code></p>
          <button onClick={() => exportPrepared(prepared.id, signed.envelope)}>Baixar pacote assinado</button>
        </div>}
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
      <p>{preview.fingerprint
        ? "Compare a impressão digital com a pessoa remetente por um canal de confiança."
        : "Pacote sem assinatura. A origem informada ainda não foi verificada."}</p>
      {preview.fingerprint && <label>Impressão digital recebida por outro canal
        <input value={expectedKey} maxLength={192} autoComplete="off" spellCheck={false}
          onChange={event => setExpectedKey(event.target.value)}/>
      </label>}
      {comparing && <p role="status">{keyMatches
        ? "A impressão digital informada corresponde à chave que assinou o pacote."
        : "A impressão digital informada diverge da chave do pacote. Confira o valor antes de salvar."}</p>}
      {duplicate && <p role="status">Já existe um pacote com este identificador.</p>}
      <button disabled={saving || Boolean(duplicate) || keyMismatch} onClick={() => void acceptPreview()}>Salvar na caixa local</button>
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
