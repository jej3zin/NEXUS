import { useState } from "react";
import { isComputeNode, planPlacement, type ComputeNode } from "./computePlacement";
import { useLocalCollection } from "./localCollection";

const maxMemoryMib = 16_777_216;
const initialCapacity = { cpu: "1", ramMib: "512", gpuMib: "0" };
type CapacityInput = typeof initialCapacity;

function readCapacity(input: CapacityInput) {
  if (!Object.values(input).every(value => /^\d+$/.test(value))) return null;
  const capacity = { cpu: Number(input.cpu), ramMib: Number(input.ramMib), gpuMib: Number(input.gpuMib) };
  return capacity.cpu >= 1 && capacity.cpu <= 4096 && capacity.ramMib >= 1 && capacity.ramMib <= maxMemoryMib &&
    capacity.gpuMib >= 0 && capacity.gpuMib <= maxMemoryMib ? capacity : null;
}

function CapacityFields({ input, onChange }: { input: CapacityInput; onChange: (input: CapacityInput) => void }) {
  return <>
    <label>CPUs lógicas <input type="number" min={1} max={4096} required value={input.cpu}
      onChange={event => onChange({ ...input, cpu: event.target.value })}/></label>
    <label>RAM (MiB) <input type="number" min={1} max={maxMemoryMib} required value={input.ramMib}
      onChange={event => onChange({ ...input, ramMib: event.target.value })}/></label>
    <label>VRAM (MiB) <input type="number" min={0} max={maxMemoryMib} required value={input.gpuMib}
      onChange={event => onChange({ ...input, gpuMib: event.target.value })}/></label>
  </>;
}

export function ComputePlacementPanel({ local }: { local: ComputeNode | null }) {
  const { items, save, refresh, conflict, error, saving } =
    useLocalCollection("nexus.compute.nodes.v1", 20, isComputeNode);
  const [name, setName] = useState("");
  const [capacity, setCapacity] = useState(initialCapacity);
  const [request, setRequest] = useState(initialCapacity);
  const [allowOtherNodes, setAllowOtherNodes] = useState(false);
  const [result, setResult] = useState("");

  async function addNode() {
    const values = readCapacity(capacity);
    if (!name.trim() || !values) return;
    if (await save([...items, { id: crypto.randomUUID(), name: name.trim(), ...values }])) {
      setName("");
      setCapacity(initialCapacity);
    }
  }

  return <section>
    <h2>Planejamento de computação</h2>
    <p>Simule a escolha de um nó com a capacidade local do Monitor ou com perfis declarados.</p>
    <details>
      <summary>Nós declarados ({items.length})</summary>
      <form inert={saving} onSubmit={event => { event.preventDefault(); void addNode(); }}>
        <label>Nome do nó <input required maxLength={60} value={name} onChange={event => setName(event.target.value)}/></label>
        <CapacityFields input={capacity} onChange={setCapacity}/>
        <button disabled={saving || !name.trim() || items.length >= 20}>Cadastrar perfil de nó</button>
      </form>
      <ul>{items.map(node => <li key={node.id}>
        {node.name} · {node.cpu} CPU · {node.ramMib} MiB RAM · {node.gpuMib} MiB VRAM{" "}
        <button disabled={saving} aria-label={`Remover nó ${node.name}`}
          onClick={() => void save(items.filter(item => item.id !== node.id))}>Remover</button>
      </li>)}</ul>
      {conflict && <button disabled={saving} onClick={() => refresh()}>Carregar inventário atual</button>}
      {error && <p role="alert">{error}</p>}
    </details>
    <form onSubmit={event => {
      event.preventDefault();
      const requirements = readCapacity(request);
      if (!requirements) return;
      const node = planPlacement(local, items, requirements, allowOtherNodes);
      setResult(node ? `Nó sugerido: ${node.name}.` : "Nenhum nó disponível atende aos requisitos informados.");
    }}>
      <fieldset>
        <legend>Requisitos da simulação</legend>
        <CapacityFields input={request} onChange={setRequest}/>
        <label><input type="checkbox" checked={allowOtherNodes} onChange={event => setAllowOtherNodes(event.target.checked)}/>
          Considerar perfis de outros nós</label>
      </fieldset>
      <button>Simular alocação</button>
    </form>
    {result && <p role="status">{result}</p>}
  </section>;
}
