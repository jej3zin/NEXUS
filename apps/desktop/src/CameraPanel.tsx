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
  const nativeSession=useRef<string|null>(null);
  const nativeTimer=useRef<number|undefined>(undefined);
  const canvas=useRef<HTMLCanvasElement>(null);
  const [nativeBusy,setNativeBusy]=useState(false);
  const [nativeReady,setNativeReady]=useState(false);

  function stopNative(){
    const session=nativeSession.current;
    nativeSession.current=null;
    if(nativeTimer.current!==undefined)window.clearTimeout(nativeTimer.current);
    nativeTimer.current=undefined;
    canvas.current?.getContext("2d")?.clearRect(0,0,320,240);
    setNativeBusy(false);setNativeReady(false);
    if(session)void invoke("camera_native_stop",{session}).catch(()=>{});
  }

  async function startNative(){
    if(!visible||document.hidden||nativeSession.current||pending.current||stream.current)return;
    if(!window.confirm("Autorizar prévia nativa de /dev/video0 por até 2 minutos? Sem áudio ou gravação."))return;
    const session=crypto.randomUUID();
    nativeSession.current=session;setNativeBusy(true);setNativeReady(false);setStatus("Abrindo câmera nativa…");
    let lastFrame=performance.now();
    try{
      await invoke("camera_native_start",{session});
      if(nativeSession.current!==session){void invoke("camera_native_stop",{session}).catch(()=>{});return;}
      async function poll(){
        if(nativeSession.current!==session)return;
        try{
          const raw=await invoke<ArrayBuffer>("camera_native_frame",{session});
          if(nativeSession.current!==session)return;
          const bytes=new Uint8Array(raw);
          if(bytes.length===320*240*3){
            const ctx=canvas.current?.getContext("2d");
            if(!ctx)throw Error("Canvas indisponível.");
            const image=ctx.createImageData(320,240);
            for(let i=0,j=0;i<bytes.length;i+=3,j+=4){
              image.data[j]=bytes[i];image.data[j+1]=bytes[i+1];image.data[j+2]=bytes[i+2];image.data[j+3]=255;
            }
            ctx.putImageData(image,0,0);
            lastFrame=performance.now();setNativeReady(true);setStatus("");
          }else if(bytes.length!==0)throw Error("Quadro nativo inválido.");
          if(performance.now()-lastFrame>8000)throw Error("Nenhum quadro nativo recebido.");
          nativeTimer.current=window.setTimeout(()=>void poll(),200);
        }catch(error){
          if(nativeSession.current!==session)return;
          stopNative();setStatus("Prévia nativa encerrada: "+String(error));
        }
      }
      void poll();
    }catch(error){
      if(nativeSession.current!==session)return;
      stopNative();setStatus("Não foi possível abrir a câmera nativa: "+String(error));
    }
  }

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
    stopNative();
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
    if (!visible || document.hidden || !media?.getUserMedia || pending.current || stream.current || nativeSession.current) return;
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
      <label>Câmera <select value={device} disabled={active || busy || nativeBusy} onChange={event => setDevice(event.target.value)}>
        <option value="">Padrão do sistema</option>
        {devices.filter(item => item.deviceId).map((item, index) =>
          <option key={item.deviceId} value={item.deviceId}>{item.label || `Câmera ${index + 1}`}</option>)}
      </select></label>
      <button disabled={active || busy || nativeBusy} onClick={() => void start()}>Ativar câmera</button>
      <button disabled={!active && !busy} onClick={stop}>Desativar câmera</button>
 
      <video className="camera-preview" ref={video} muted playsInline hidden={!active}
        aria-label="Prévia local da câmera"/>
    </>}
    <button disabled={active||busy||nativeBusy} onClick={()=>void startNative()}>Prévia nativa GStreamer</button>
    <button disabled={!nativeBusy} onClick={()=>{stopNative();setStatus("Câmera desligada.");}}>Encerrar prévia nativa</button>
    <p role="status">{status||(nativeBusy?(nativeReady?"Câmera nativa em uso · 320×240 · 5 FPS":"Aguardando quadro nativo…"):active?(previewReady?"Câmera em uso · prévia local":"Aguardando vídeo da câmera…"):busy?"Abrindo câmera…":"Câmera desligada")}</p>
    <canvas className="camera-preview" ref={canvas} width={320} height={240} hidden={!nativeReady} aria-label="Prévia nativa local da câmera"/>
  </section>;
}
