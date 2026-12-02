import { ComputeBenchmarkPanel } from "./ComputeBenchmarkPanel";
import { invoke } from "@tauri-apps/api/core";
import { useState } from "react";
import { isComputeNode, planPlacement, type ComputeNode } from "./computePlacement";
import { useLocalCollection } from "./localCollection";

const unknownLocal: ComputeNode = { id: "local", name: "Este dispositivo", cpu: null, ramMib: null, gpuMib: null };
const resourceLabels = { cpu: "CPU (núcleos lógicos)", ramMib: "RAM (MiB)", gpuMib: "VRAM (MiB)", npu: "Aceleradores NPU" };

const maxMemoryMib = 16_777_216;
const initialCapacity = { cpu: "1", ramMib: "512", gpuMib: "0", npu: "0", model: "" };
type CapacityInput = typeof initialCapacity;

function readCapacity(input: CapacityInput) {
  if (![input.cpu, input.ramMib, input.gpuMib, input.npu].every(value => /^\d+$/.test(value))) return null;
  if (input.model && !/^[0-9a-f]{64}$/.test(input.model)) return null;
  const capacity = { cpu: Number(input.cpu), ramMib: Number(input.ramMib), gpuMib: Number(input.gpuMib), npu: Number(input.npu), model: input.model || undefined };
  return capacity.cpu >= 1 && capacity.cpu <= 4096 && capacity.ramMib >= 1 && capacity.ramMib <= maxMemoryMib &&
    capacity.gpuMib >= 0 && capacity.gpuMib <= maxMemoryMib && capacity.npu <= 256 ? capacity : null;
}

function CapacityFields({ input, onChange }: { input: CapacityInput; onChange: (input: CapacityInput) => void }) {
  return <>
    <label>CPUs lógicas <input type="number" min={1} max={4096} required value={input.cpu}
      onChange={event => onChange({ ...input, cpu: event.target.value })}/></label>
    <label>RAM (MiB) <input type="number" min={1} max={maxMemoryMib} required value={input.ramMib}
      onChange={event => onChange({ ...input, ramMib: event.target.value })}/></label>
    <label>VRAM (MiB) <input type="number" min={0} max={maxMemoryMib} required value={input.gpuMib}
      onChange={event => onChange({ ...input, gpuMib: event.target.value })}/></label>
    <label>NPUs <input type="number" required min={0} max={256} value={input.npu}
      onChange={event => onChange({ ...input, npu: event.target.value })}/></label>
    <label>Digest SHA-256 do modelo (opcional) <input maxLength={64} pattern="[0-9a-f]{64}" value={input.model}
      onChange={event => onChange({ ...input, model: event.target.value.trim() })}/></label>
  </>;
}

export function ComputePlacementPanel({ local }: { local: ComputeNode | null }) {
  const { items, save, refresh, conflict, error, saving } =
    useLocalCollection("nexus.compute.nodes.v1", 20, isComputeNode);
  const [name, setName] = useState("");
  const [capacity, setCapacity] = useState(initialCapacity);
  const [peer, setPeer] = useState("");
  const [cost, setCost] = useState("0");
  const [request, setRequest] = useState(initialCapacity);
  const [allowOtherNodes, setAllowOtherNodes] = useState(false);
  const [planning, setPlanning] = useState(false);
  const [result, setResult] = useState<{ plan: ReturnType<typeof planPlacement>; time: Date }>();

  async function addNode() {
    const values = readCapacity(capacity);
    if (!name.trim() || !values) return;
    if (await save([...items, { id: crypto.randomUUID(), name: name.trim(), cost: Number(cost), peer: peer || undefined, ...values }])) {
      setName("");
      setCapacity(initialCapacity);
      setPeer("");
    }
  }

  return <><section>
    <h2>Planejamento de computação</h2>
    <p>Simule a escolha de um nó com a capacidade local do Monitor ou com perfis declarados.</p>
    <details>
      <summary>Nós declarados ({items.length})</summary>
      <form inert={saving} onSubmit={event => { event.preventDefault(); void addNode(); }}>
        <label>Nome do nó <input required maxLength={60} value={name} onChange={event => setName(event.target.value)}/></label>
        <CapacityFields input={capacity} onChange={setCapacity}/>
        <label>ID de execução cadastrado (opcional) <input maxLength={32} pattern="[a-z][a-z0-9_\-]{0,31}"
          value={peer} onChange={e => setPeer(e.target.value)} /></label>
        <label>Custo relativo <input type="number" min={0} max={10000} required value={cost} onChange={e => setCost(e.target.value)}/></label>
        <button disabled={saving || !name.trim() || items.length >= 20}>Cadastrar perfil de nó</button>
      </form>
      <ul>{items.map(node => <li key={node.id}>
        {node.name} · {node.cpu} CPU · {node.ramMib} MiB RAM · {node.gpuMib} MiB VRAM · {node.npu ?? "?"} NPU · custo {node.cost ?? "desconhecido"}{" "}
        <button disabled={saving} aria-label={`Remover nó ${node.name}`}
          onClick={() => void save(items.filter(item => item.id !== node.id))}>Remover</button>
      </li>)}</ul>
      {conflict && <button disabled={saving} onClick={() => refresh()}>Carregar inventário atual</button>}
      {error && <p role="alert">{error}</p>}
    </details>
    <form onSubmit={async event => {
      event.preventDefault();
      const requirements = readCapacity(request);
      if (!requirements || planning) return;
      setPlanning(true);
      const candidate = { ...(local ?? unknownLocal) };
      try {
        if (requirements.model) {
          const catalog = await invoke<{ installed: { digest: string }[] }>("backend_model_router", { action: "catalog", payload: {} });
          candidate.model = catalog.installed.find(model => model.digest === requirements.model)?.digest;
        }
      } catch { /* An unavailable catalog cannot satisfy a digest requirement. */ }
      setResult({ plan: planPlacement(candidate, items, requirements, allowOtherNodes), time: new Date() });
      setPlanning(false);
    }}>
      <fieldset>
        <legend>Requisitos da simulação</legend>
        <CapacityFields input={request} onChange={setRequest}/>
        <label><input type="checkbox" checked={allowOtherNodes} onChange={event => setAllowOtherNodes(event.target.checked)}/>
          Considerar perfis de outros nós</label>
      </fieldset>
      <button disabled={planning}>{planning ? "Consultando capacidade…" : "Simular alocação"}</button>
    </form>
    {result && <div>
      <p role="status">{result.plan.recommended
        ? `Nó sugerido: ${result.plan.recommended.name}.`
        : "Nenhum nó avaliado atende aos requisitos informados."}</p>
      <p>Simulação em <time dateTime={result.time.toISOString()}>{result.time.toLocaleString("pt-BR")}</time>.</p>
      <ul>{result.plan.assessments.map(({ node, included, issues, modelMismatch }) => <li key={node.id}>
        <strong>{node.name}</strong>
        {!included ? " · Fora desta simulação" : modelMismatch ? " · Modelo exigido não confirmado" : issues.length === 0 ? " · Atende aos requisitos" :
          <ul>{issues.map(({ resource, required, available }) => <li key={resource}>
            {resourceLabels[resource]} · exigido: {required} · {available === null ? "capacidade desconhecida" : `disponível: ${available}`}
          </li>)}</ul>}
      </li>)}</ul>
    </div>}
  </section><ComputeBenchmarkPanel suggested={result?.plan.recommended?.id === "local" ? "local" :
    items.find(item => item.id === result?.plan.recommended?.id)?.peer}/></>;
}
