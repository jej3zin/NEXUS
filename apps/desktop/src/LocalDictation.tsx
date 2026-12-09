import { invoke } from "@tauri-apps/api/core";
import {listen} from "@tauri-apps/api/event";
import {authorizeInput,verifyInput,watchInput,type InputObservation} from "./localInputGuard";
import { Mic } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";

type Recognition = EventTarget & {
  processLocally: boolean;
  lang: string;
  interimResults?: boolean;
  start(): void;
  stop(): void;
  abort(): void;
};
type RecognitionConstructor = new () => Recognition;
type ResultEvent = Event & {
  results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }>;
};

type RecognitionHost = {
    SpeechRecognition?: RecognitionConstructor;
    webkitSpeechRecognition?: RecognitionConstructor;
};

export function localRecognizer(host: RecognitionHost): Recognition | undefined {
  const Recognizer = host.SpeechRecognition ?? host.webkitSpeechRecognition;
  if (!Recognizer) return;
  try {
    const recognition = new Recognizer();
    if (!("processLocally" in recognition)) return;
    recognition.processLocally = true;
    return recognition.processLocally ? recognition : undefined;
  } catch {
    return undefined;
  }
}

type Session = {
  recognition: Recognition;
  timer: number;
  transcript: string;
  stopWatch:()=>void;
  observation:InputObservation;
};

export function LocalDictation({ nativeAvailable, missing, microphones, checkStatus, onCheck, disabled, recording, setRecording, onTranscript, onConversation, conversationAvailable, visible }: {
  nativeAvailable: boolean;
  missing?: string[];
  microphones?: { id: string; label: string }[];
  checkStatus: "checking" | "ready" | "error";
  onCheck: () => void;
  disabled: boolean;
  recording: boolean;
  setRecording: (recording: boolean) => void;
  onTranscript: (text: string) => void;
  onConversation: (text: string) => void;
  conversationAvailable: boolean;
  visible: boolean;
}) {
  const panelId = useId();
  const [open, setOpen] = useState(false);
  const [device, setDevice] = useState("default");
  const selectedDevice = microphones?.some(item => item.id === device) ? device : "default";
  const [language, setLanguage] = useState("pt-BR");
  const [status, setStatus] = useState("");
  const [partial,setPartial]=useState("");
  const [checkingPermission,setCheckingPermission]=useState(false);
  const [supported] = useState(() => Boolean(localRecognizer(window as Window & RecognitionHost)));
  const active = useRef<Session | null>(null);
  const starting=useRef(false);
  const alive=useRef(true);
  const currentDisabled=useRef(disabled);currentDisabled.current=disabled;
  const currentVisible=useRef(visible);currentVisible.current=visible;
  const currentConversationAvailable=useRef(conversationAvailable);currentConversationAvailable.current=conversationAvailable;
  const captureGeneration=useRef(0);
  const nativeSession = useRef<{ timer: number; canceled: boolean } | null>(null);

  useEffect(()=>{let alive=true;const sub=listen<{partial?:string;phase?:string}>("nexus-voice-input",e=>{if(alive&&nativeSession.current&&!nativeSession.current.canceled){if(typeof e.payload.partial==="string")setPartial(e.payload.partial.slice(0,4000));if(e.payload.phase==="transcribe")setStatus("Transcrevendo localmente…");}});return()=>{alive=false;void sub.then(unlisten=>unlisten()).catch(()=>{});};},[]);
  function controlNative(finish: boolean) {
    const session = nativeSession.current;
    if (!session) return;
    window.clearTimeout(session.timer);
    if (!finish) session.canceled = true;
    setStatus(finish ? "Transcrevendo localmente…" : "Cancelando ditado…");
    void invoke("voice_control", { finish }).catch(() => setStatus("Controle de voz indisponível."));
  }

  function startNative(conversation = false) {
    const session = {
      canceled: false,
      timer: window.setTimeout(() => setStatus("Transcrevendo localmente…"), 17000),
    };
    nativeSession.current = session;
    setRecording(true);
    setStatus("Microfone em uso. A captura dura até 15 segundos.");
    void invoke<string>("voice_transcribe", { language, input: selectedDevice }).then(text => {
      if (session.canceled || !currentVisible.current || document.hidden) {
        setStatus("Captura descartada.");
        return;
      }
      if (!text.trim()) {setStatus("Nenhuma fala reconhecida.");return;}
      if (conversation) onConversation(text);
      else onTranscript(text);
      setStatus(conversation ? "Fala reconhecida. Preparando resposta do NEXUS…" : "Transcrição inserida. Revise antes de enviar.");
    }).catch(error => {
      setStatus(session.canceled ? "Ditado descartado." : String(error));
    }).finally(() => {
      window.clearTimeout(session.timer);
      nativeSession.current = null;
      setPartial("");
      setRecording(false);
    });
  }

  function discard() {
    const session = active.current;
    if (!session) return;
    active.current = null;
    session.stopWatch();
    setPartial("");
    window.clearTimeout(session.timer);
    try { session.recognition.abort(); } catch { /* The engine may have already stopped. */ }
  }

  useEffect(() => {alive.current=true;return () => {
    alive.current=false;
    discard();
    const session = nativeSession.current;
    if (session) {
      session.canceled = true;
      window.clearTimeout(session.timer);
      void invoke("voice_control", { finish: false }).catch(() => {});
    }
  };}, []);

  useEffect(()=>{
    function cancelHidden(){
      if(currentVisible.current&&!document.hidden)return;
      captureGeneration.current++;
      if(nativeSession.current)controlNative(false);
      else if(active.current||starting.current){discard();setRecording(false);setStatus("Captura interrompida ao sair do Início.");}
    }
    cancelHidden();
    document.addEventListener("visibilitychange",cancelHidden);
    return()=>document.removeEventListener("visibilitychange",cancelHidden);
  },[visible]);

  async function start(conversation = false) {
    if (disabled || !visible || document.hidden || starting.current || active.current || nativeSession.current) return;
    if(conversation&&(!nativeAvailable||!conversationAvailable))return;
    if(!window.confirm(conversation
      ?"Autorizar uma fala local de até 15 segundos, envio automático ao chat e resposta falada? O microfone não será reaberto automaticamente."
      :"Autorizar o uso do microfone nesta sessão de ditado local?"))return;
    const ticket=++captureGeneration.current;
    starting.current=true;setCheckingPermission(true);setRecording(true);
    let observation:InputObservation;
    try{observation=await authorizeInput("voice.capture");}
    catch{if(alive.current){setStatus("Microfone bloqueado ou Guardian indisponível.");setRecording(false);}return;}
    finally{starting.current=false;if(alive.current)setCheckingPermission(false);}
    if(!alive.current)return;
    if(ticket!==captureGeneration.current||currentDisabled.current||!currentVisible.current||document.hidden||
       (conversation&&!currentConversationAvailable.current)){setRecording(false);return;}
    setPartial("");
    if (nativeAvailable) {
      startNative(conversation);
      return;
    }
    const recognition = localRecognizer(window as Window & RecognitionHost);
    if (!recognition) {
      setRecording(false);setStatus("Reconhecimento local indisponível. Digite sua mensagem.");
      return;
    }

    recognition.lang = language;
    if("interimResults" in recognition) recognition.interimResults=true;
    const session:Session = { recognition, timer: 0, transcript: "",stopWatch:()=>{},observation };
    active.current = session;
    session.stopWatch=watchInput("voice.capture",observation,()=>{if(active.current===session){discard();setRecording(false);setStatus("Ditado interrompido pelo Guardian.");}});
    recognition.addEventListener("result", event => {
      if (active.current !== session) return;
      const results=Array.from((event as ResultEvent).results);
      setPartial(results.map(result=>result[0].transcript).join(" ").slice(0,4000));
      session.transcript = results
        .filter(result => result.isFinal)
        .map(result => result[0].transcript.trim())
        .filter(Boolean).join(" ").slice(0, 4000);
    });
    recognition.addEventListener("end", async () => {
      if (active.current !== session) return;
      window.clearTimeout(session.timer);
      const allowed=await verifyInput("voice.capture",session.observation);
      if(active.current!==session)return;
      active.current = null;session.stopWatch();
      setPartial("");setRecording(false);
      if(!allowed){setStatus("Ditado descartado pelo Guardian.");return;}
      if (session.transcript) onTranscript(session.transcript);
      setStatus(session.transcript
        ? "Transcrição inserida. Revise antes de enviar."
        : "Nenhuma fala reconhecida. Tente novamente ou digite sua mensagem.");
    });
    recognition.addEventListener("error", event => {
      if (active.current !== session) return;
      discard();
      setRecording(false);
      const { error } = event as Event & { error?: string };
      setStatus(error === "not-allowed" || error === "service-not-allowed"
        ? "Microfone negado. Digite sua mensagem ou revise a permissão do sistema."
        : "Reconhecimento local indisponível. Confira o microfone e o pacote do idioma.");
    });

    setRecording(true);
    setStatus("Microfone em uso. A captura encerra em até 15 segundos.");
    session.timer = window.setTimeout(() => {
      if (active.current !== session) return;
      discard();
      setRecording(false);
      setStatus("Tempo de captura atingido. Tente novamente ou digite sua mensagem.");
    }, 15000);
    try {
      recognition.start();
    } catch {
      discard();
      setRecording(false);
      setStatus("Não foi possível iniciar o microfone. Digite sua mensagem.");
    }
  }

  return <>
    <button type="button" className="chat-microphone" aria-label="Microfone"
      title={recording ? "Concluir ditado" : "Ditado local"}
      aria-expanded={open} aria-controls={panelId} disabled={checkingPermission} onClick={() => {
        if(recording){if(nativeSession.current){controlNative(true);return;}setStatus("Finalizando ditado…");try{active.current?.recognition.stop();}catch{discard();setRecording(false);setStatus("Não foi possível concluir o ditado.");}return;}
        if (!open) onCheck();
        setOpen(!open);
      }}>
      <Mic size={17} aria-hidden="true"/>
    </button>
    <fieldset id={panelId} className="chat-dictation" hidden={!open}>
    <button type="button" disabled={recording || checkStatus === "checking"} onClick={onCheck}>Verificar configuração</button>
    {checkStatus === "checking" && <p role="status">Verificando os requisitos do ditado…</p>}
    {checkStatus === "error" && <p role="status">Não foi possível consultar a configuração nativa.</p>}
    {!supported && !nativeAvailable && checkStatus === "ready" && <p role="status">
      Ditado local indisponível. {missing?.length ? `Falta configurar: ${missing.join(", ")}.` : "Você pode digitar sua mensagem."}
    </p>}
    {(nativeAvailable || (microphones?.length ?? 0) > 0) && <label>Microfone <select value={selectedDevice} disabled={recording || disabled || checkStatus === "checking"}
      onChange={event => setDevice(event.target.value)}>
      <option value="default">Padrão do sistema</option>
      {microphones?.map(item => <option key={item.id} value={item.id}>{item.label}</option>)}
    </select></label>}
    {(supported || nativeAvailable) && <>
    <p>{nativeAvailable ? "Ditado nativo configurado." : "Ditado local do WebView disponível."} Clique em Ativar microfone para testar a captura.</p>

    <label>Idioma do ditado <select value={language} disabled={recording || disabled}
      onChange={event => setLanguage(event.target.value)}>
      <option value="pt-BR">Português (Brasil)</option>
      <option value="en-US">Inglês (Estados Unidos)</option>
      <option value="es-ES">Espanhol (Espanha)</option>
    </select></label>
    <button type="button" disabled={disabled || recording || checkingPermission} onClick={()=>void start()}>Ativar microfone</button>
    {nativeAvailable&&<>
      <button type="button" disabled={disabled||recording||checkingPermission||!conversationAvailable} onClick={()=>void start(true)}>Conversar por voz</button>
      <p>Conversa por voz: uma fala por vez, envio automático e resposta falada de até 500 caracteres. Use o chat vazio, sem anexos ou busca de memória, com voz local disponível.</p>
    </>}
    <button type="button" disabled={!recording||checkingPermission} onClick={() => {
      if (nativeSession.current) { controlNative(true); return; }
      setStatus("Finalizando ditado…");
      try {
        active.current?.recognition.stop();
      } catch {
        discard();
        setRecording(false);
        setStatus("Não foi possível concluir o ditado.");
      }
    }}>Concluir ditado</button>
    <button type="button" disabled={!recording||checkingPermission} onClick={() => {
      if (nativeSession.current) { controlNative(false); return; }
      discard();
      setRecording(false);
      setStatus("Ditado descartado.");
    }}>Cancelar ditado</button>
    {partial&&<p aria-live="polite">Transcrição parcial: {partial}</p>}
    <p role="status">{status}</p>
    </>}
    </fieldset>
  </>;
}
