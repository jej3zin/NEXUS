import { invoke } from "@tauri-apps/api/core";
import { useEffect, useRef, useState } from "react";

export function CameraPanel({ visible }: { visible: boolean }) {
  const media = navigator.mediaDevices;
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]);
  const [device, setDevice] = useState("");
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  const [active, setActive] = useState(false);
  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const generation = useRef(0);
  const pending = useRef(false);

  async function refreshDevices() {
    if (!media?.enumerateDevices) return;
    try {
      const cameras = (await media.enumerateDevices()).filter(item => item.kind === "videoinput");
      setDevices(cameras);
      setDevice(previous => cameras.some(item => item.deviceId === previous) ? previous : "");
    } catch {
      setStatus("Não foi possível listar as câmeras.");
    }
  }

  function stop() {
    generation.current++;
    if (pending.current) {
      void invoke("camera_preview_permission", { allow: false }).catch(() => {});
    }
    stream.current?.getTracks().forEach(track => track.stop());
    stream.current = null;
    if (video.current) video.current.srcObject = null;
    setActive(false);
  }

  useEffect(() => {
    if (!visible) return;
    void refreshDevices();
    const update = () => { void refreshDevices(); };
    const onVisibility = () => { if (document.hidden) stop(); };
    media?.addEventListener("devicechange", update);
    document.addEventListener("visibilitychange", onVisibility);
    return () => {
      media?.removeEventListener("devicechange", update);
      document.removeEventListener("visibilitychange", onVisibility);
      stop();
    };
  }, [media, visible]);

  async function start() {
    if (!visible || document.hidden || !media?.getUserMedia || pending.current || stream.current) return;
    const request = ++generation.current;
    pending.current = true;
    setBusy(true);
    setStatus("");
    try {
      await invoke("camera_preview_permission", { allow: true });
      if (request !== generation.current) return;
      const next = await media.getUserMedia({
        audio: false,
        video: {
          ...(device ? { deviceId: { exact: device } } : {}),
          width: { ideal: 640, max: 640 },
          height: { ideal: 480, max: 480 },
          frameRate: { ideal: 15, max: 15 },
        },
      });
      if (request !== generation.current || document.hidden || !video.current) {
        next.getTracks().forEach(track => track.stop());
        return;
      }
      stream.current = next;
      video.current.srcObject = next;
      next.getVideoTracks().forEach(track => track.addEventListener("ended", () => {
        if (stream.current !== next) return;
        stop();
        setStatus("A câmera foi desconectada.");
      }, { once: true }));
      setActive(true);
      void refreshDevices();
    } catch (error) {
      if (request !== generation.current) return;
      const denied = error instanceof DOMException && error.name === "NotAllowedError";
      setStatus(denied ? "Permissão de câmera negada." : "Não foi possível abrir a câmera selecionada.");
    } finally {
      await invoke("camera_preview_permission", { allow: false }).catch(() => {});
      pending.current = false;
      setBusy(false);
    }
  }

  return <section>
    <h2>Prévia da câmera</h2>
    {!media?.getUserMedia ? <p>Captura de câmera indisponível neste WebView.</p> : <>
      <label>Câmera <select value={device} disabled={active || busy} onChange={event => setDevice(event.target.value)}>
        <option value="">Padrão do sistema</option>
        {devices.filter(item => item.deviceId).map((item, index) =>
          <option key={item.deviceId} value={item.deviceId}>{item.label || `Câmera ${index + 1}`}</option>)}
      </select></label>
      <button disabled={active || busy} onClick={() => void start()}>Ativar câmera</button>
      <button disabled={!active && !busy} onClick={stop}>Desativar câmera</button>
      <p role="status">{status || (active ? "Câmera em uso · prévia local" : busy ? "Abrindo câmera…" : "Câmera desligada")}</p>
      <video className="camera-preview" ref={video} autoPlay muted playsInline hidden={!active}
        aria-label="Prévia local da câmera"/>
    </>}
  </section>;
}
