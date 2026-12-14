import { isTauri } from "@tauri-apps/api/core";
import { useEffect, useRef, useState } from "react";
import { readEnvironment, sensorChooser } from "./environmentalSensor";

export function EnvironmentalSensorPanel() {
  const active = useRef<AbortController | null>(null);
  const [reading, setReading] = useState(false);
  const [status, setStatus] = useState("");
  const [result, setResult] = useState<Awaited<ReturnType<typeof readEnvironment>>>();
  const chooser = isTauri() ? sensorChooser() : undefined;

  useEffect(() => () => {
    active.current?.abort();
    active.current = null;
  }, []);

  async function read() {
    if (!chooser || active.current) return;
    const request = new AbortController();
    active.current = request;
    setReading(true);
    setResult(undefined);
    setStatus("Selecione o sensor para obter uma leitura.");
    try {
      const sample = await readEnvironment(chooser, request);
      if (!request.signal.aborted) {
        setResult(sample);
        setStatus("Leitura concluída. Sensor desconectado.");
      }
    } catch (error) {
      if (active.current === request && request.signal.aborted && request.signal.reason instanceof Error && request.signal.reason.name !== "AbortError") {
        setStatus(request.signal.reason.message);
      } else if (active.current === request && !request.signal.aborted) {
        setStatus(error instanceof DOMException && error.name === "NotFoundError"
          ? "Nenhum sensor selecionado."
          : "Falha na leitura. Verifique a conexão e o suporte a temperatura ou umidade.");
      }
    } finally {
      if (active.current === request) {
        active.current = null;
        setReading(false);
      }
    }
  }

  function cancel() {
    active.current?.abort();
    setStatus("Leitura cancelada. Se o seletor estiver aberto, feche-o.");
  }

  return <section>
    <h2>Sensor ambiental Bluetooth</h2>
    {chooser ? <>
      <button disabled={reading} onClick={() => void read()}>Selecionar sensor e ler</button>
      {reading && <button onClick={cancel}>Cancelar leitura</button>}
    </> : <p>O sensor requer o desktop NEXUS com suporte a Web Bluetooth e acesso ao Guardian.</p>}
    <p role="status">{status}</p>
    {result && <dl>
      {result.celsius !== null && <><dt>Temperatura</dt><dd>{result.celsius.toLocaleString()} °C</dd></>}
      {result.percent !== null && <><dt>Umidade relativa</dt><dd>{result.percent.toLocaleString()} %</dd></>}
    </dl>}
  </section>;
}
