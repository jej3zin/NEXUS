import {useRef, useState, type FormEvent} from "react";
import {invoke} from "@tauri-apps/api/core";

type Verification = {
  signature_valid: boolean;
  artifact_matches: boolean;
  fingerprint_matches: boolean;
  integrity_valid: boolean;
  trust: "not_evaluated" | "unknown" | "active" | "retired" | "revoked" | "unavailable";
};

const trustLabels: Record<Verification["trust"], string> = {
  not_evaluated: "Não avaliada", unavailable: "Registro local indisponível", unknown: "Chave desconhecida nesta instalação",
  active: "Chave ativa no registro local", retired: "Chave substituída no registro local", revoked: "Chave revogada no registro local",
};

const fields = [
  {id: "manifest", label: "Manifesto canônico", maximum: 4096},
  {id: "artifact", label: "Arquivo original", maximum: 16 * 1024 * 1024},
  {id: "key", label: "Chave pública Ed25519 (32 bytes)", exact: 32},
  {id: "signature", label: "Assinatura Ed25519 (64 bytes)", exact: 64},
] as const;

export function SealPanel() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<Verification>();
  const pending = useRef(false);

  async function verify(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending.current) return;
    const form = new FormData(event.currentTarget);
    pending.current = true;
    setBusy(true);
    setResult(undefined);
    setError("");
    try {
      const files = fields.map(field => {
        const file = form.get(field.id);
        if (!(file instanceof File) || ("exact" in field ? file.size !== field.exact :
          file.size > field.maximum || (field.id === "manifest" && file.size === 0))) {
          throw new Error(`Confira o tamanho de ${field.label.toLocaleLowerCase("pt-BR")}.`);
        }
        return file;
      });
      const [manifest, artifact, key, signature] = await Promise.all(files.map(file => file.arrayBuffer()));
      const payload = new Uint8Array(98 + manifest.byteLength + artifact.byteLength);
      new DataView(payload.buffer).setUint16(0, manifest.byteLength);
      payload.set(new Uint8Array(key), 2);
      payload.set(new Uint8Array(signature), 34);
      payload.set(new Uint8Array(manifest), 98);
      payload.set(new Uint8Array(artifact), 98 + manifest.byteLength);
      setResult(await invoke<Verification>("backend_verify_seal", payload));
    } catch (failure) {
      setError(failure instanceof Error ? failure.message :
        typeof failure === "string" ? failure : "Verificador local indisponível.");
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }

  return <section>
    <h2>Verificar Selo de Origem</h2>
    <form onSubmit={event => void verify(event)}>
      <fieldset disabled={busy} onChange={() => {setResult(undefined); setError("");}}>
        <legend>Arquivos locais</legend>
        {fields.map(field => <p key={field.id}><label>{field.label}
          <input type="file" name={field.id} required/>
        </label></p>)}
        <button type="submit">{busy ? "Verificando…" : "Verificar integridade"}</button>
      </fieldset>
    </form>
    {error && <p role="alert">{error}</p>}
    {result && <div role="status">
      <strong>{result.integrity_valid ? "Integridade confirmada" : "Falha na verificação de integridade"}</strong>
      <dl className="spectral-metrics">
        <div><dt>Assinatura</dt><dd>{result.signature_valid ? "Válida" : "Inválida"}</dd></div>
        <div><dt>Arquivo</dt><dd>{result.artifact_matches ? "Digest correspondente" : "Digest divergente"}</dd></div>
        <div><dt>Impressão da chave</dt><dd>{result.fingerprint_matches ? "Correspondente" : "Divergente"}</dd></div>
        <div><dt>Confiança e revogação</dt><dd>{trustLabels[result.trust]}</dd></div>
      </dl>
    </div>}
  </section>;
}
