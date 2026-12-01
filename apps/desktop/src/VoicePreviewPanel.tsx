import { AVATAR_CHANGED, AVATAR_KEY, AVATAR_PRESETS, decodeAvatar, type AvatarPreset } from "./avatarPreferences";
import { invoke } from "@tauri-apps/api/core";
import {authorizeInput,verifyInput,watchInput,type InputObservation} from "./localInputGuard";
import { useEffect, useRef, useState } from "react";

const nativeVoices = {
  "pt-BR": "Português (Brasil)",
  "en-US": "Inglês (Estados Unidos)",
  "es": "Espanhol",
  "pt-BR+f3": "Português (Brasil) · Ana",
  "pt-BR+m3": "Português (Brasil) · Arthur",
};

type VoicePreferences = { voice: string; rate: number; volume: number; announce: boolean };

function readPreset() {
  try { return decodeAvatar(window.localStorage.getItem(AVATAR_KEY)).preset; }
  catch { return "spectral"; }
}

function readPreferences(preset: AvatarPreset): VoicePreferences {
  const defaults = {
    voice: preset === "ana" ? "native:pt-BR+f3" : preset === "arthur" ? "native:pt-BR+m3" : "",
    rate: 1, volume: 100, announce: false,
  };
  try {
    const saved = JSON.parse(window.localStorage.getItem(`nexus.voice.${preset}`) ?? "null");
    return {
      voice: typeof saved?.voice === "string" && saved.voice.length <= 500 ? saved.voice : defaults.voice,
      rate: [0.8, 1, 1.2].includes(saved?.rate) ? saved.rate : defaults.rate,
      volume: Number.isInteger(saved?.volume) && saved.volume >= 0 && saved.volume <= 100 ? saved.volume : defaults.volume,
      announce: saved?.announce === true,
    };
  } catch { return defaults; }
}

export function VoicePreviewPanel({ reply, replyId, nativeAvailable, disabled, onActivity, conversationId }: {
  reply?: string;
  replyId?: number;
  conversationId?: string;
  nativeAvailable: boolean;
  disabled: boolean;
  onActivity?: (speaking:boolean)=>void;
}) {
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);
  const [preset, setPreset] = useState<AvatarPreset>(readPreset);
  const [preferences, setPreferences] = useState(() => readPreferences(preset));
  const { voice: voiceId, rate, volume, announce } = preferences;
  const [text, setText] = useState("");
  const [status, setStatus] = useState("");
  const previousReply = useRef(replyId);
  const previousConversation=useRef(conversationId);
  const speech = window.speechSynthesis;
  const current = useRef<SpeechSynthesisUtterance | null>(null);
  const nativeSession = useRef<{ canceled: boolean } | null>(null);
  const [nativePlaying, setNativePlaying] = useState(false);
  const [authorizing,setAuthorizing]=useState(false);
  const startGeneration=useRef(0);
  const starting=useRef(false);
  const stopWatch=useRef<(()=>void)|null>(null);
  const alive=useRef(true);
  const disabledRef=useRef(disabled);disabledRef.current=disabled;
  const volumeRef=useRef(volume);volumeRef.current=volume;
  const [webPlaying,setWebPlaying]=useState(false);
  useEffect(()=>{onActivity?.(nativePlaying||webPlaying);return()=>onActivity?.(false);},[nativePlaying,webPlaying,onActivity]);
  const isNative = nativeAvailable && Object.hasOwn(nativeVoices, voiceId.slice(7)) && voiceId.startsWith("native:");
  const voiceAvailable = isNative || voices.some(voice => 'web:' + voice.voiceURI === voiceId);

  function stop() {
    startGeneration.current++;starting.current=false;setAuthorizing(false);
    stopWatch.current?.();stopWatch.current=null;
    current.current = null;
    speech?.cancel();
    setWebPlaying(false);
    if (nativeSession.current) {
      nativeSession.current.canceled = true;
      setStatus("Interrupção solicitada…");
      void invoke("voice_control", { finish: false }).catch(() => setStatus("Controle de voz indisponível."));
      return;
    }
    setStatus("Reprodução interrompida.");
  }

  useEffect(() => {
    function change(event: Event) {
      const next = (event as CustomEvent<AvatarPreset>).detail;
      if (!Object.hasOwn(AVATAR_PRESETS, next)) return;
      setPreset(next);
      setPreferences(readPreferences(next));
    }
    window.addEventListener(AVATAR_CHANGED, change);
    return () => window.removeEventListener(AVATAR_CHANGED, change);
  }, []);

  function save(change: Partial<VoicePreferences>) {
    const next = { ...preferences, ...change };
    setPreferences(next);
    try { window.localStorage.setItem(`nexus.voice.${preset}`, JSON.stringify(next)); }
    catch { /* Preferences still apply in this window. */ }
  }

  useEffect(() => {
    if (!speech) return;
    const refresh = () => setVoices(speech.getVoices().filter(voice => voice.localService));
    refresh();
    speech.addEventListener("voiceschanged", refresh);
    return () => {
      speech.removeEventListener("voiceschanged", refresh);
      current.current = null;
      speech.cancel();
    };
  }, [speech]);

  useEffect(()=>{alive.current=true;return()=>{alive.current=false;startGeneration.current++;stopWatch.current?.();stopWatch.current=null;if(nativeSession.current){nativeSession.current.canceled=true;void invoke("voice_control",{finish:false}).catch(()=>{});}};},[]);
  useEffect(()=>{if(disabled&&(starting.current||current.current||nativeSession.current))stop();},[disabled]);

  async function speak(message: string) {
    if (disabled || volume === 0 || starting.current || nativeSession.current || current.current || !message.trim()) return;
    const generation=++startGeneration.current;
    starting.current=true;setAuthorizing(true);
    let observation:InputObservation;
    try{observation=await authorizeInput("voice.speak");}
    catch{if(alive.current&&generation===startGeneration.current)setStatus("Voz bloqueada ou Guardian indisponível.");return;}
    finally{if(alive.current&&generation===startGeneration.current){starting.current=false;setAuthorizing(false);}}
    if(!alive.current||generation!==startGeneration.current||disabledRef.current||volumeRef.current===0||nativeSession.current)return;
    if (isNative) {
      const session = { canceled: false };
      nativeSession.current = session;
      current.current = null;
      speech?.cancel();
      setNativePlaying(true);
      setStatus("Reproduzindo…");
      void invoke("voice_speak", { voice: voiceId.slice(7), rate: Math.round(rate * 100), volume, text: message.trim() })
        .then(() => { setStatus(session.canceled ? "Reprodução encerrada." : "Reprodução concluída."); })
        .catch(error => { setStatus(String(error)); })
        .finally(() => { nativeSession.current = null; setNativePlaying(false); });
      return;
    }
    if(!await verifyInput("voice.speak",observation)||!alive.current||generation!==startGeneration.current||disabledRef.current||volumeRef.current===0)return;
    const voice = speech?.getVoices().find(item => item.localService && 'web:' + item.voiceURI === voiceId);
    if (!voice) return;
    current.current = null;
    speech.cancel();
    const utterance = new SpeechSynthesisUtterance(message.trim());
    utterance.voice = voice;
    utterance.lang = voice.lang;
    utterance.rate = rate;
    utterance.volume = volume / 100;
    utterance.onstart=()=>{if(current.current===utterance)setWebPlaying(true);};
    utterance.onend = () => {
      if (current.current !== utterance) return;
      current.current = null;
      stopWatch.current?.();stopWatch.current=null;
      setWebPlaying(false);
      setStatus("Reprodução concluída.");
    };
    utterance.onerror = event => {
      if (current.current !== utterance) return;
      current.current = null;
      stopWatch.current?.();stopWatch.current=null;
      setWebPlaying(false);
      setStatus(event.error === "canceled" || event.error === "interrupted"
        ? "Reprodução interrompida." : "Voz local indisponível.");
    };
    setStatus("Reproduzindo…");
    current.current = utterance;
    stopWatch.current=watchInput("voice.speak",observation,()=>{if(current.current===utterance){stop();setStatus("Voz interrompida pelo Guardian.");}});
    try{speech.speak(utterance);}catch{stop();setStatus("Voz local indisponível.");}
  }

  useEffect(() => {
    const sameConversation=previousConversation.current===conversationId;
    previousConversation.current=conversationId;
    const changed = sameConversation && replyId !== undefined && replyId !== previousReply.current;
    previousReply.current = replyId;
    if (changed && announce && voiceAvailable && !current.current) speak("A resposta está pronta.");
  }, [replyId, conversationId, announce, voiceAvailable, disabled, volume, rate, voiceId, speech]);

  return <section>
    <h2>Prévia de voz local</h2>
    {!nativeAvailable && voices.length === 0 && <p>Nenhuma voz local disponível. No Linux, instale eSpeak NG para reproduzir a prévia.</p>}
    <label>Voz de {AVATAR_PRESETS[preset]} <select disabled={!nativeAvailable && voices.length === 0} value={voiceAvailable ? voiceId : ""} onChange={event => save({ voice: event.target.value })}>
      <option value="">Selecione uma voz</option>
      {nativeAvailable && Object.entries(nativeVoices).map(([id, label]) => <option key={id} value={`native:${id}`}>{label} · eSpeak NG</option>)}
      {voices.map(voice => <option key={voice.voiceURI} value={`web:${voice.voiceURI}`}>{voice.name} ({voice.lang})</option>)}
    </select></label>
    <label>Velocidade da voz <select value={rate} onChange={event => save({ rate: Number(event.target.value) })}>
      <option value={0.8}>Lenta</option>
      <option value={1}>Normal</option>
      <option value={1.2}>Rápida</option>
    </select></label>
    <label>Volume <input type="range" min={0} max={100} value={volume}
      onChange={event => {
        const next = Number(event.target.value);
        save({ volume: next });
        if (next === 0 && (starting.current || current.current || nativeSession.current)) stop();
      }}/></label>
    <label><input type="checkbox" checked={announce} onChange={event => save({ announce: event.target.checked })}/>
      Anunciar conclusão da resposta</label>
    <button disabled={!reply?.trim()} onClick={() => setText((reply ?? "").slice(0, 500))}>
      Usar resposta do chat na prévia
    </button>
    <label>Texto da prévia <textarea maxLength={500} value={text} onChange={event => setText(event.target.value)}/></label>
    <button disabled={disabled || authorizing || nativePlaying || webPlaying || !voiceAvailable || volume === 0 || !text.trim()} onClick={() => speak(text)}>Ouvir prévia</button>
    <button disabled={!authorizing && !nativePlaying && !webPlaying} onClick={stop}>Parar áudio</button>
    {status && <p role="status">{status}</p>}
  </section>;
}
