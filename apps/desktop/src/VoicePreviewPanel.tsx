import {
  activeProfile, AVATAR_CHANGED, AVATAR_PRESETS, isNativeVoice, NATIVE_VOICES, conversationVoice,
  profileKey, readAvatar, type AvatarContext, type AvatarPreset,
} from "./avatarPreferences";
import { invoke } from "@tauri-apps/api/core";
import {spokenText} from "./spokenText";
import {authorizeInput,verifyInput,watchInput,type InputObservation} from "./localInputGuard";
import { useEffect, useRef, useState } from "react";

type VoicePreferences = { voice: string; rate: number; volume: number; announce: boolean };

export function readPreferences(profileId: string, preset: AvatarPreset): VoicePreferences {
  const defaults = {
    voice: preset === "ana" ? "native:pt-BR+f3" : preset === "arthur" ? "native:pt-BR+m3" : "",
    rate: 1, volume: 100, announce: false,
  };
  try {
    const saved = JSON.parse(window.localStorage.getItem(profileKey(`nexus.voice.${preset}`, profileId)) ?? "null");
    return {
      voice: typeof saved?.voice === "string" && saved.voice.length <= 500 ? saved.voice : defaults.voice,
      rate: [0.8, 1, 1.2].includes(saved?.rate) ? saved.rate : defaults.rate,
      volume: Number.isInteger(saved?.volume) && saved.volume >= 0 && saved.volume <= 100 ? saved.volume : defaults.volume,
      announce: saved?.announce === true,
    };
  } catch { return defaults; }
}

export function VoicePreviewPanel({ reply, replyId, nativeAvailable, neuralVoices, disabled, onActivity, conversationId }: {
  reply?: string;
  replyId?: number;
  conversationId?: string;
  nativeAvailable: boolean;
  neuralVoices?: string[];
  disabled: boolean;
  onActivity?: (speaking:boolean)=>void;
}) {
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);
  const [{ profileId, avatar }, setContext] = useState<AvatarContext>(() => {
    const profileId = activeProfile();
    return { profileId, avatar: readAvatar(profileId) };
  });
  const { preset, voice: appearanceVoice } = avatar;
  const [preferences, setPreferences] = useState(() => readPreferences(profileId, preset));
  const { rate, volume, announce } = preferences;
  const voiceId = appearanceVoice ? `native:${appearanceVoice}` : preferences.voice;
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
  const isNative = nativeAvailable && isNativeVoice(voiceId.slice(7)) && voiceId.startsWith("native:");
  const voiceAvailable = isNative || voices.some(voice => 'web:' + voice.voiceURI === voiceId);
  const announcementVoice = nativeAvailable ? `native:${conversationVoice(avatar)}` :
    (voices.find(voice => voice.lang.toLowerCase().replace("_", "-") === "pt-br")?.voiceURI ?? "");
  const announcementVoiceId = nativeAvailable ? announcementVoice : announcementVoice ? `web:${announcementVoice}` : "";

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
      const next = (event as CustomEvent<AvatarContext>).detail;
      if (!next?.avatar || !Object.hasOwn(AVATAR_PRESETS, next.avatar.preset)) return;
      if (next.profileId !== profileId) {
        if (starting.current || current.current || nativeSession.current) stop();
        setText("");
        setStatus("");
      }
      setContext(next);
      setPreferences(readPreferences(next.profileId, next.avatar.preset));
    }
    window.addEventListener(AVATAR_CHANGED, change);
    return () => window.removeEventListener(AVATAR_CHANGED, change);
  }, [profileId, speech]);

  function save(change: Partial<VoicePreferences>) {
    const next = { ...preferences, ...change };
    setPreferences(next);
    try { window.localStorage.setItem(profileKey(`nexus.voice.${preset}`, profileId), JSON.stringify(next)); }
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

  async function speak(message: string, selectedVoiceId = voiceId) {
    message=spokenText(message);
    if (disabled || volume === 0 || starting.current || nativeSession.current || current.current || !message.trim()) return;
    const generation=++startGeneration.current;
    starting.current=true;setAuthorizing(true);
    let observation:InputObservation;
    try{observation=await authorizeInput("voice.speak");}
    catch{if(alive.current&&generation===startGeneration.current)setStatus("Voz bloqueada ou Guardian indisponível.");return;}
    finally{if(alive.current&&generation===startGeneration.current){starting.current=false;setAuthorizing(false);}}
    if(!alive.current||generation!==startGeneration.current||disabledRef.current||volumeRef.current===0||nativeSession.current)return;
    if (nativeAvailable && selectedVoiceId.startsWith("native:") && isNativeVoice(selectedVoiceId.slice(7))) {
      const session = { canceled: false };
      nativeSession.current = session;
      current.current = null;
      speech?.cancel();
      setNativePlaying(true);
      setStatus("Reproduzindo…");
      void invoke("voice_speak", { voice: selectedVoiceId.slice(7), rate: Math.round(rate * 100), volume, text: message.trim() })
        .then(() => { setStatus(session.canceled ? "Reprodução encerrada." : "Reprodução concluída."); })
        .catch(error => { setStatus(String(error)); })
        .finally(() => { nativeSession.current = null; setNativePlaying(false); });
      return;
    }
    if(!await verifyInput("voice.speak",observation)||!alive.current||generation!==startGeneration.current||disabledRef.current||volumeRef.current===0)return;
    const voice = speech?.getVoices().find(item => item.localService && 'web:' + item.voiceURI === selectedVoiceId);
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
    if (changed && announce && announcementVoiceId && !current.current) speak("A resposta está pronta.", announcementVoiceId);
  }, [replyId, conversationId, announce, announcementVoiceId, disabled, volume, rate, voiceId, speech]);

  return <section>
    <h2>Prévia de voz local</h2>
    {nativeAvailable&&<p role="status">Síntese: {neuralVoices?.includes(voiceId.slice(7))&&voiceId.startsWith("native:")?"Piper neural local":"eSpeak NG (voz nativa padrão) ou voz local do sistema"}</p>}
    {!nativeAvailable && voices.length === 0 && <p>Nenhuma voz local disponível. No Linux, instale eSpeak NG para reproduzir a prévia.</p>}
    {appearanceVoice && <p>Voz do Armário: {NATIVE_VOICES[appearanceVoice]} · voz local
      {!nativeAvailable && " (indisponível)"}.</p>}
    {!appearanceVoice && <label>Voz de {AVATAR_PRESETS[preset]} <select disabled={!nativeAvailable && voices.length === 0} value={voiceAvailable ? voiceId : ""} onChange={event => save({ voice: event.target.value })}>
      <option value="">Selecione uma voz</option>
      {nativeAvailable && Object.entries(NATIVE_VOICES).map(([id, label]) => <option key={id} value={`native:${id}`}>{label} · voz local</option>)}
      {voices.map(voice => <option key={voice.voiceURI} value={`web:${voice.voiceURI}`}>{voice.name} ({voice.lang})</option>)}
    </select></label>}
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
    <button disabled={!reply?.trim()} onClick={() => setText(spokenText(reply ?? ""))}>
      Usar resposta do chat na prévia
    </button>
    <label>Texto da prévia <textarea maxLength={500} value={text} onChange={event => setText(event.target.value)}/></label>
    <button disabled={disabled || authorizing || nativePlaying || webPlaying || !voiceAvailable || volume === 0 || !text.trim()} onClick={() => speak(text)}>Ouvir prévia</button>
    <button disabled={!authorizing && !nativePlaying && !webPlaying} onClick={stop}>Parar áudio</button>
    {status && <p role="status">{status}</p>}
  </section>;
}
