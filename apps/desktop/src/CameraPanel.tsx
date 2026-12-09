import { invoke } from "@tauri-apps/api/core";
import {authorizeInput,verifyInput,watchInput} from "./localInputGuard";
import { useEffect, useRef, useState } from "react";

export function CameraPanel({ visible }: { visible: boolean }) {
  const media = navigator.mediaDevices;
  const [devices, setDevices] = useState<MediaDeviceInfo[]>([]);
  const [device, setDevice] = useState("");
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  const [active, setActive] = useState(false);
  const [previewReady, setPreviewReady] = useState(false);
  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);
  const generation = useRef(0);
  const pending = useRef(false);
  const stopWatch=useRef<(()=>void)|null>(null);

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
    stopWatch.current?.();stopWatch.current=null;
    if (pending.current) {
      void invoke("camera_preview_permission", { allow: false }).catch(() => {});
    }
    stream.current?.getTracks().forEach(track => track.stop());
    stream.current = null;
    if (video.current) video.current.srcObject = null;
    setActive(false);
    setPreviewReady(false);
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

  // WebKit may accept a camera stream while the video element is still hidden.
  // Begin playback after React has made the element visible; permission alone
  // is not proof of a displayed frame.
  useEffect(() => {
    const el = video.current;
    const current = stream.current;
    if (!active || !visible || !el || !current) return;
    let alive = true;
    const fail = () => {
      if (!alive || stream.current !== current) return;
      stop();
      setStatus("Captura interrompida: a prévia não apresentou vídeo.");
    };
    const ready = () => {
      if (alive && stream.current === current && !el.paused &&
          el.readyState >= HTMLMediaElement.HAVE_CURRENT_DATA && el.videoWidth > 0) {
        window.clearTimeout(timer);
        setPreviewReady(true);
      }
    };
    const timer = window.setTimeout(fail, 8000);
    el.addEventListener("playing", ready);
    el.addEventListener("loadeddata", ready);
    el.addEventListener("timeupdate", ready);
    el.addEventListener("error", fail);
    void el.play().then(ready, fail);
    return () => {
      alive = false;
      window.clearTimeout(timer);
      el.removeEventListener("playing", ready);
      el.removeEventListener("loadeddata", ready);
      el.removeEventListener("timeupdate", ready);
      el.removeEventListener("error", fail);
    };
  }, [active, visible]);

  async function start() {
    if (!visible || document.hidden || !media?.getUserMedia || pending.current || stream.current) return;
    if(!window.confirm("Autorizar a prévia local da câmera até ser desligada?"))return;
    const request = ++generation.current;
    pending.current = true;
    setBusy(true);
    setStatus("");
    let acquired: MediaStream | null = null;
    try {
      const observation=await authorizeInput("camera.preview");
      if(request!==generation.current)return;
      stopWatch.current=watchInput("camera.preview",observation,()=>{if(request===generation.current){stop();setStatus("Câmera interrompida pelo Guardian.");}});
      await invoke("camera_preview_permission", { allow: true });
      if (request !== generation.current) return;
      const next = acquired = await media.getUserMedia({
        audio: false,
        video: {
          ...(device ? { deviceId: { exact: device } } : {}),
          // Let WebKit negotiate a supported mode instead of excluding the
          // device with hard constraints. Limit work with ideal preferences.
          width: { ideal: 640 },
          height: { ideal: 480 },
          frameRate: { ideal: 30 },
        },
      });
      const valid=await verifyInput("camera.preview",observation);
      if (!valid || request !== generation.current || document.hidden || !video.current) {
        next.getTracks().forEach(track => track.stop());
        if(!valid&&request===generation.current){stop();setStatus("Câmera bloqueada pelo Guardian.");}
        return;
      }
      // Even if a WebView ignores ideal hints, refuse unexpectedly large modes.
      const settings=next.getVideoTracks()[0]?.getSettings();
      if(!settings||(settings.width??0)>1920||(settings.height??0)>1080||(settings.frameRate??0)>60){
        stop();setStatus("Modo de captura fora dos limites locais.");return;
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
      stop();
      const name = error instanceof DOMException ? error.name : "";
      const reasons:Record<string,string> = {
        NotAllowedError:"Permissão de câmera negada.",
        NotFoundError:"O WebKit não encontrou uma câmera de captura compatível.",
        OverconstrainedError:"A câmera não oferece a configuração de captura solicitada.",
        NotReadableError:"A câmera está indisponível, ocupada ou não pode ser lida pelo WebKit.",
        AbortError:"A abertura da câmera foi interrompida.",
        SecurityError:"Captura bloqueada pela segurança do WebView.",
      };
      setStatus(reasons[name] || "Não foi possível abrir a câmera selecionada.");
    } finally {
      // Also dispose of streams acquired before a failed Guardian recheck.
      if (acquired && stream.current !== acquired) acquired.getTracks().forEach(track => track.stop());
      await invoke("camera_preview_permission", { allow: false }).catch(() => {});
      pending.current = false;
      if(!stream.current){stopWatch.current?.();stopWatch.current=null;}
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
      <p role="status">{status || (active ? (previewReady ? "Câmera em uso · prévia local" : "Aguardando vídeo da câmera…") : busy ? "Abrindo câmera…" : "Câmera desligada")}</p>
      <video className="camera-preview" ref={video} muted playsInline hidden={!active}
        aria-label="Prévia local da câmera"/>
    </>}
  </section>;
}
