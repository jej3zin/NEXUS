import { useEffect, useRef, useState } from "react";
import { invoke } from "@tauri-apps/api/core";

type Job = { id: string; peer: string };
type Receipt = Job & { bytes: number; elapsed_ns: number };

export function ComputeBenchmarkPanel({ suggested }: { suggested?: string }) {
  const [peers, setPeers] = useState(["local"]);
  const [peer, setPeer] = useState("local");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [receipt, setReceipt] = useState<Receipt>();
  const [retry, setRetry] = useState<Job>();
  const active = useRef<Job | undefined>(undefined);
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    return () => {
      alive.current = false;
      if (active.current) void invoke("backend_compute", { action: "cancel", id: active.current.id }).catch(() => {});
    };
  }, []);

  async function refresh() {
    try {
      const data = await invoke<{peers: string[]}>("backend_compute", { action: "peers" });
      if (!alive.current) return;
      setPeers(data.peers);
      if (!data.peers.includes(peer)) { setPeer("local"); setRetry(undefined); }
      setMessage("Inventário atualizado.");
    } catch { if (alive.current) setMessage("Inventário de execução indisponível."); }
  }
  async function run(job: Job) {
    if (active.current || (job.peer !== "local" && !window.confirm("Enviar benchmark sintético ao nó " + job.peer + "?"))) return;
    active.current = job;
    setBusy(true); setMessage("Executando benchmark…"); setReceipt(undefined); setRetry(undefined);
    try {
      const result = await invoke<Receipt>("backend_compute", { action: "run", ...job, confirmed: true });
      if (alive.current) { setReceipt(result); setMessage(""); }
    } catch (error) {
      if (alive.current) { setRetry(job); setMessage("Benchmark sem conclusão confirmada. " + String(error)); }
    } finally {
      active.current = undefined;
      if (alive.current) setBusy(false);
    }
  }
  return <section><h2>Benchmark de computação</h2>
    <p>Compara CPU com 16 MiB de dados sintéticos gerados no próprio nó.</p>
    <button disabled={busy} onClick={() => void refresh()}>Consultar nós autorizados</button>
    <label>Nó de execução <select disabled={busy} value={peer} onChange={e => {
      setPeer(e.target.value); setRetry(undefined); setReceipt(undefined); setMessage("");
    }}>{peers.map(id => <option value={id} key={id}>{id === "local" ? "Este dispositivo" : id}</option>)}</select></label>
    <button disabled={busy} onClick={() => void run({ id: crypto.randomUUID(), peer })}>Executar benchmark</button>
    {suggested && suggested !== peer && peers.includes(suggested) &&
      <button disabled={busy} onClick={() => { setPeer(suggested); setRetry(undefined); setReceipt(undefined); setMessage(""); }}>
        Usar nó sugerido · {suggested}
      </button>}
    {busy && <button onClick={async () => {
      const job = active.current;
      if (!job) return;
      try {
        const result = await invoke<{requested: boolean}>("backend_compute", { action: "cancel", id: job.id });
        if (alive.current && active.current === job && result.requested) setMessage("Cancelamento solicitado.");
      } catch { if (alive.current && active.current === job) setMessage("Falha ao solicitar cancelamento."); }
    }}>Cancelar benchmark</button>}
    {retry && <button onClick={() => void run(retry)}>Tentar novamente com o mesmo identificador</button>}
    <p role="status">{receipt ? `Concluído em ${receipt.peer}: ${(receipt.bytes / 1048576).toFixed(0)} MiB em ${(receipt.elapsed_ns / 1000000).toFixed(2)} ms.` : message}</p>
  </section>;
}
