import {useEffect, useRef, useState, type FormEvent} from "react";
import {SpectralFigure} from "./SpectralViews";
import {invoke} from "@tauri-apps/api/core";

type Key = {fingerprint: string; status: "active" | "retired" | "revoked"; created_at: string; changed_at: string | null};
type Identity = {instance_id: string; keys: Key[]; authority: "local_installation"};
type Seal = {manifest: string; public_key: string; signature: string; receipt: string};
const maxArtifact = 16 * 1024 * 1024;
const keyLabels = {active: "Ativa", retired: "Substituída", revoked: "Revogada"};

function binaryDownload(hex: string) {
  return `data:application/octet-stream;base64,${btoa(
    String.fromCharCode(...(hex.match(/../g) ?? []).map(pair => Number.parseInt(pair, 16))),
  )}`;
}

export function SigningIdentityPanel({visible}: {visible: boolean}) {
  const pending = useRef(false);
  const [identity, setIdentity] = useState<Identity | null>();
  const [action, setAction] = useState<"create" | "rotate" | "revoke" | "sign">();
  const [target, setTarget] = useState("");
  const [seal, setSeal] = useState<Seal>();
  const [error, setError] = useState("");
  const [receipts, setReceipts] = useState<string[]>();
  const [busy, setBusy] = useState(false);

  async function refreshReceipts(receipt?: string) {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setError("");
    try {
      if (receipt) setSeal(await invoke<Seal>("backend_seal_receipts", {receipt}));
      else setReceipts((await invoke<{items: string[]}>("backend_seal_receipts")).items);
    } catch (failure) {
      setError(typeof failure === "string" ? failure : "Histórico de selos indisponível.");
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }

  async function refresh() {
    try {
      setIdentity(await invoke<Identity | null>("backend_seal_identity", {action: "info"}));
    } catch {
      setError("Não foi possível consultar a identidade local.");
    }
  }

  useEffect(() => {if (visible) void refresh();}, [visible]);
  const active = identity?.keys.at(-1);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending.current || !action) return;
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const passphrase = String(form.get("passphrase") ?? "");
    const newPassphrase = String(form.get("newPassphrase") ?? "");
    const verb = {create: "criar uma identidade de assinatura", rotate: "substituir a chave de assinatura",
      revoke: "revogar permanentemente a chave selecionada", sign: "assinar este arquivo"}[action];
    if (!window.confirm(`Confirma ${verb} neste computador?`)) return;

    pending.current = true;
    setBusy(true);
    setError("");
    setSeal(undefined);
    formElement.reset();
    try {
      if (action === "sign") {
        const file = form.get("artifact");
        const password = new TextEncoder().encode(passphrase);
        if (!(file instanceof File) || file.size > maxArtifact || password.length < 16 || password.length > 256) {
          password.fill(0);
          throw new Error("Escolha um arquivo de até 16 MiB e uma frase secreta de 16 a 256 bytes.");
        }
        const artifact = await file.arrayBuffer();
        const payload = new Uint8Array(2 + password.length + artifact.byteLength);
        new DataView(payload.buffer).setUint16(0, password.length);
        payload.set(password, 2);
        payload.set(new Uint8Array(artifact), 2 + password.length);
        password.fill(0);
        try {
          setSeal(await invoke<Seal>("backend_sign_seal", payload));
          setReceipts(undefined);
        } finally {
          payload.fill(0, 2, 2 + new DataView(payload.buffer).getUint16(0));
        }
      } else {
        setIdentity(await invoke<Identity>("backend_seal_identity", {
          action, passphrase, newPassphrase: action === "rotate" ? newPassphrase : undefined,
          fingerprint: action === "revoke" ? target : undefined,
        }));
      }
      setAction(undefined);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message :
        typeof failure === "string" ? failure : "Operação de assinatura indisponível.");
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }

  return <section>
    <h2>Identidade e assinatura local</h2>
    {identity === undefined && <button type="button" onClick={() => void refresh()}>Consultar identidade</button>}
    {identity === null && <p>Nenhuma identidade criada nesta instalação.</p>}
    {identity && <SpectralFigure kind="seal" publicId={identity.instance_id}/>}
    {identity && <p>Instalação · <code>{identity.instance_id}</code> · Geração de referência NX-001</p>}
    {identity === null && <button disabled={busy} type="button" onClick={() => setAction("create")}>Criar identidade</button>}
    {identity && <>
      <button disabled={busy || active?.status !== "active"} type="button" onClick={() => setAction("sign")}>Assinar arquivo local</button>
      <button disabled={busy || identity.keys.length >= 32} type="button" onClick={() => setAction("rotate")}>Substituir chave</button>
      <details>
        <summary>Linhagem das chaves desta instalação</summary>
        <ul>{identity.keys.map(key => <li key={key.fingerprint}>
          <p>{keyLabels[key.status]} · <time dateTime={key.created_at}>{new Date(key.created_at).toLocaleString("pt-BR")}</time></p>
          <p><code>{key.fingerprint}</code></p>
          {key.changed_at && <p>Última mudança · <time dateTime={key.changed_at}>{new Date(key.changed_at).toLocaleString("pt-BR")}</time></p>}
          {key.status !== "revoked" && <button disabled={busy} type="button" onClick={() => {
            setTarget(key.fingerprint);
            setAction("revoke");
          }}>Revogar chave</button>}
        </li>)}</ul>
      </details>
    </>}
    {action && <form key={action} onSubmit={event => void submit(event)}>
      <fieldset disabled={busy}>
        <legend>{{create: "Criar identidade", rotate: "Substituir chave", revoke: "Revogar chave",
          sign: "Assinar arquivo local"}[action]}</legend>
        {action === "sign" && <label>Arquivo até 16 MiB <input type="file" name="artifact" required/></label>}
        {action === "revoke" && <p>Chave selecionada · <code>{target}</code></p>}
        <label>Frase secreta <input type="password" name="passphrase" required minLength={16} maxLength={256}
          autoComplete={action === "create" ? "new-password" : "current-password"}/></label>
        {action === "rotate" && <label>Nova frase secreta <input type="password" name="newPassphrase"
          required minLength={16} maxLength={256} autoComplete="new-password"/></label>}
        <button type="submit">{busy ? "Processando…" : "Revisar e confirmar"}</button>
        <button type="button" onClick={() => setAction(undefined)}>Cancelar</button>
      </fieldset>
    </form>}
    <button type="button" disabled={busy} onClick={() => void refreshReceipts()}>Consultar selos emitidos</button>
    {receipts?.length === 0 && <p>Nenhum selo registrado.</p>}
    {receipts && receipts.length > 0 && <ul>{receipts.map(receipt => <li key={receipt}>
      <button type="button" disabled={busy} onClick={() => void refreshReceipts(receipt)}>
        {receipt.slice(0, 16)} · {receipt.slice(17, 29)}
      </button>
    </li>)}</ul>}
    {error && <p role="alert">{error}</p>}
    {seal && <div role="status">
      <p>Registro do selo · <code>{seal.receipt}</code>. Salve os arquivos públicos junto ao original.</p>
      <ul>
        <li><a href={`data:application/json;charset=utf-8,${encodeURIComponent(seal.manifest)}`} download="nexus-manifesto.json">Baixar manifesto</a></li>
        <li><a href={binaryDownload(seal.public_key)} download="nexus-chave-publica.bin">Baixar chave pública</a></li>
        <li><a href={binaryDownload(seal.signature)} download="nexus-assinatura.bin">Baixar assinatura</a></li>
      </ul>
    </div>}
  </section>;
}
