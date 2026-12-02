import { invoke, isTauri } from "@tauri-apps/api/core";
import { EnvironmentalSensorPanel } from "./EnvironmentalSensorPanel";
import { useState } from "react";

type NativePlatform = { version: 1; platform: string; architecture: string; linuxVoiceAdapter: boolean };
type ClientReport = {
  native: NativePlatform | null;
  cameraApi: boolean;
  speechApi: boolean;
  cryptoApi: boolean;
};

export function DeviceCapabilitiesPanel({ visible }: { visible: boolean }) {
  const [report, setReport] = useState<ClientReport>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function inspect() {
    setBusy(true);
    setError("");
    setReport(undefined);
    try {
      const native = isTauri() ? await invoke<NativePlatform>("client_platform") : null;
      if (native && native.version !== 1) throw new Error("Unsupported client contract");
      setReport({
        native,
        cameraApi: typeof navigator.mediaDevices?.getUserMedia === "function",
        speechApi: typeof window.speechSynthesis?.speak === "function",
        cryptoApi: typeof window.crypto?.subtle?.verify === "function",
      });
    } catch {
      setError("Não foi possível consultar as capacidades deste cliente.");
    } finally {
      setBusy(false);
    }
  }

  return <><section>
    <h2>Capacidades deste cliente</h2>
    <button disabled={busy} onClick={() => void inspect()}>{busy ? "Consultando…" : "Consultar cliente"}</button>
    {error && <p role="alert">{error}</p>}
    {report && <dl>
      <dt>Ambiente</dt><dd>{report.native ? `Tauri · ${report.native.platform} · ${report.native.architecture}` : "Navegador"}</dd>
      <dt>Adaptador de voz Linux</dt><dd>{report.native?.linuxVoiceAdapter ? "Incluído neste cliente" : "Indisponível"}</dd>
      <dt>API de captura de mídia</dt><dd>{report.cameraApi ? "Disponível" : "Indisponível"}</dd>
      <dt>API de síntese de voz</dt><dd>{report.speechApi ? "Disponível" : "Indisponível"}</dd>
      <dt>API de verificação de assinaturas</dt><dd>{report.cryptoApi ? "Disponível" : "Indisponível"}</dd>
    </dl>}
  </section>{visible && <EnvironmentalSensorPanel/>}</>;
}
