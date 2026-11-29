import { Mic } from "lucide-react";
import { useEffect, useId, useRef, useState } from "react";

type Recognition = EventTarget & {
  processLocally: boolean;
  lang: string;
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
};

export function LocalDictation({ disabled, recording, setRecording, onTranscript }: {
  disabled: boolean;
  recording: boolean;
  setRecording: (recording: boolean) => void;
  onTranscript: (text: string) => void;
}) {
  const panelId = useId();
  const [open, setOpen] = useState(false);
  const [language, setLanguage] = useState("pt-BR");
  const [status, setStatus] = useState("");
  const [supported] = useState(() => Boolean(localRecognizer(window as Window & RecognitionHost)));
  const active = useRef<Session | null>(null);

  function discard() {
    const session = active.current;
    if (!session) return;
    active.current = null;
    window.clearTimeout(session.timer);
    try { session.recognition.abort(); } catch { /* The engine may have already stopped. */ }
  }

  useEffect(() => discard, []);

  function start() {
    if (disabled || active.current) return;
    const recognition = localRecognizer(window as Window & RecognitionHost);
    if (!recognition) {
      setStatus("Reconhecimento local indisponível. Digite sua mensagem.");
      return;
    }

    recognition.lang = language;
    const session = { recognition, timer: 0, transcript: "" };
    active.current = session;
    recognition.addEventListener("result", event => {
      if (active.current !== session) return;
      session.transcript = Array.from((event as ResultEvent).results)
        .filter(result => result.isFinal)
        .map(result => result[0].transcript.trim())
        .filter(Boolean).join(" ").slice(0, 4000);
    });
    recognition.addEventListener("end", () => {
      if (active.current !== session) return;
      active.current = null;
      window.clearTimeout(session.timer);
      setRecording(false);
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
      title={recording ? "Microfone em uso" : "Ditado local"}
      aria-expanded={open} aria-controls={panelId} onClick={() => setOpen(previous => recording || !previous)}>
      <Mic size={17} aria-hidden="true"/>
    </button>
    <fieldset id={panelId} className="chat-dictation" hidden={!open}>
    {!supported ? <p role="status">Ditado local indisponível neste WebView. Você pode digitar sua mensagem.</p> : <>

    <label>Idioma do ditado <select value={language} disabled={recording || disabled}
      onChange={event => setLanguage(event.target.value)}>
      <option value="pt-BR">Português (Brasil)</option>
      <option value="en-US">Inglês (Estados Unidos)</option>
      <option value="es-ES">Espanhol (Espanha)</option>
    </select></label>
    <button type="button" disabled={disabled || recording} onClick={start}>Ativar microfone</button>
    <button type="button" disabled={!recording} onClick={() => {
      setStatus("Finalizando ditado…");
      try {
        active.current?.recognition.stop();
      } catch {
        discard();
        setRecording(false);
        setStatus("Não foi possível concluir o ditado.");
      }
    }}>Concluir ditado</button>
    <button type="button" disabled={!recording} onClick={() => {
      discard();
      setRecording(false);
      setStatus("Ditado descartado.");
    }}>Cancelar ditado</button>
    <p role="status">{status}</p>
    </>}
    </fieldset>
  </>;
}
