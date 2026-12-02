import { invoke } from "@tauri-apps/api/core";
import { useState } from "react";

const movement = { north: "Norte", east: "Leste", south: "Sul", west: "Oeste", wait: "Aguardar" };
const reasons = {
  boundary: "limite da grade", obstacle: "obstáculo", interlock_open: "intertravamento aberto",
  telemetry_lost: "telemetria perdida", emergency_stop: "parada de emergência",
};
type Move = keyof typeof movement;
type Fault = "interlock_open" | "telemetry_lost" | "emergency_stop";
type Result = {
  version: 1;
  mode: "simulation";
  trace: [number, number][];
  completed: number;
  stopped_before: number | null;
  reason: keyof typeof reasons | null;
};

export function GridSimulationPanel() {
  const [moves, setMoves] = useState<Move[]>([]);
  const [blocks, setBlocks] = useState<number[]>([]);
  const [fault, setFault] = useState<Fault | "">("");
  const [step, setStep] = useState(1);
  const [report, setReport] = useState<Result>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function simulate() {
    setReport(undefined);
    setError("");
    setBusy(true);
    try {
      const result = await invoke<Result>("simulate_grid", {
        moves, obstacles: blocks.map(cell => [cell % 8, Math.floor(cell / 8)]),
        faultKind: fault || null, faultStep: fault ? step : null,
      });
      if (result.version !== 1 || result.mode !== "simulation" || !result.trace.length) {
        throw new Error("Contrato de simulação incompatível.");
      }
      setReport(result);
    } catch {
      setError("Simulação indisponível. Verifique a conexão local e o estado do Guardian.");
    } finally {
      setBusy(false);
    }
  }

  function clearResult() {
    setReport(undefined);
    setError("");
  }

  const path = new Set(report?.trace.map(([x, y]) => y * 8 + x));
  const end = report?.trace.at(-1);
  return <section className="grid-simulation">
    <h2>Simulador de robótica</h2>
    <p>Comece na origem (0, 0). Marque obstáculos na grade e adicione passos ao percurso virtual.</p>
    <fieldset disabled={busy}>
      <legend>Mapa de obstáculos</legend>
      <div className="simulation-map">
        {Array.from({ length: 64 }, (_, index) => {
          const x = index % 8;
          const y = 7 - Math.floor(index / 8);
          const cell = y * 8 + x;
          const blocked = blocks.includes(cell);
          return <button key={cell} type="button" aria-label={`Obstáculo em ${x}, ${y}`}
            aria-pressed={blocked} disabled={cell === 0 || (!blocked && blocks.length >= 32)}
            title={`(${x}, ${y})`}
            onClick={() => {
              clearResult();
              setBlocks(blocked ? blocks.filter(item => item !== cell) : [...blocks, cell]);
            }}>
            {blocked ? "×" : end?.[0] === x && end[1] === y ? "●" : cell === 0 ? "⌂" : path.has(cell) ? "•" : "·"}
          </button>;
        })}
      </div>
    </fieldset>
    <fieldset disabled={busy}><legend>Percurso ({moves.length}/64)</legend>
      {Object.entries(movement).map(([key, label]) => <button key={key} disabled={moves.length >= 64}
        onClick={() => { clearResult(); setMoves([...moves, key as Move]); }}>{label}</button>)}
      {moves.length > 0 && <>
        <p>{moves.map(key => movement[key]).join(" → ")}</p>
        <button onClick={() => { clearResult(); setMoves(moves.slice(0, -1)); setStep(Math.max(1, Math.min(step, moves.length - 1))); }}>Desfazer passo</button>
      </>}
      <label>Falha simulada <select value={fault} onChange={event => {clearResult(); setFault(event.target.value as Fault | "");}}>
        <option value="">Nenhuma</option>
        <option value="interlock_open">Intertravamento aberto</option>
        <option value="telemetry_lost">Perda de telemetria</option>
        <option value="emergency_stop">Parada de emergência</option>
      </select></label>
      {fault && <label>Antes do passo <input type="number" min={1} max={moves.length || 1} value={step}
        onChange={event => {clearResult(); setStep(Number(event.target.value));}}/></label>}
      <button disabled={!moves.length || Boolean(fault && (!Number.isInteger(step) || step < 1 || step > moves.length))}
        onClick={() => void simulate()}>{busy ? "Simulando…" : "Simular percurso"}</button>
    </fieldset>
    {error && <p role="alert">{error}</p>}
    {report && end && <p role="status">{report.reason
      ? `Interrompido antes do passo ${report.stopped_before}: ${reasons[report.reason]}.`
      : "Percurso concluído."} Passos realizados: {report.completed}. Posição final: ({end.join(", ")}).</p>}
  </section>;
}
