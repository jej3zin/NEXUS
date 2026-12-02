import {
  activeProfile, AVATAR_CHANGED, AVATAR_PRESETS, isNativeVoice, NATIVE_VOICES,
  profileKey, readAvatar, type AvatarContext, type AvatarPreset,
} from "./avatarPreferences";
import { invoke } from "@tauri-apps/api/core";
import { useEffect, useRef, useState } from "react";

type VoicePreferences = { voice: string; rate: number; volume: number; announce: boolean };

function readPreferences(profileId: string, preset: AvatarPreset): VoicePreferences {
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

export function VoicePreviewPanel({ reply, replyId, nativeAvailable, disabled }: {
  reply?: string;
  replyId?: number;
  nativeAvailable: boolean;
  disabled: boolean;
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
  const speech = window.speechSynthesis;
  const current = useRef<SpeechSynthesisUtterance | null>(null);
  const nativeSession = useRef<{ canceled: boolean } | null>(null);
  const [nativePlaying, setNativePlaying] = useState(false);
  const isNative = nativeAvailable && isNativeVoice(voiceId.slice(7)) && voiceId.startsWith("native:");
  const voiceAvailable = isNative || voices.some(voice => 'web:' + voice.voiceURI === voiceId);

  function stop() {
    current.current = null;
    speech?.cancel();
    if (nativeSession.current) {
      nativeSession.current.canceled = true;
      void invoke("voice_control", { finish: false }).catch(() => setStatus("Controle de voz indisponível."));
    }
    setStatus("Reprodução interrompida.");
  }

  useEffect(() => {
    function change(event: Event) {
      const next = (event as CustomEvent<AvatarContext>).detail;
      if (!next?.avatar || !Object.hasOwn(AVATAR_PRESETS, next.avatar.preset)) return;
      if (next.profileId !== profileId) {
        if (current.current || nativeSession.current) stop();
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

  function speak(message: string) {
    if (disabled || volume === 0 || nativeSession.current || !message.trim()) return;
    if (isNative) {
      const session = { canceled: false };
      nativeSession.current = session;
      current.current = null;
      speech?.cancel();
      setNativePlaying(true);
      setStatus("Reproduzindo…");
      void invoke("voice_speak", { voice: voiceId.slice(7), rate: Math.round(rate * 100), volume, text: message.trim() })
        .then(() => { if (!session.canceled) setStatus("Reprodução concluída."); })
        .catch(error => { if (!session.canceled) setStatus(String(error)); })
        .finally(() => { nativeSession.current = null; setNativePlaying(false); });
      return;
    }
    const voice = speech?.getVoices().find(item => item.localService && 'web:' + item.voiceURI === voiceId);
    if (!voice) return;
    current.current = null;
    speech.cancel();
    const utterance = new SpeechSynthesisUtterance(message.trim());
    utterance.voice = voice;
    utterance.lang = voice.lang;
    utterance.rate = rate;
    utterance.volume = volume / 100;
    utterance.onend = () => {
      if (current.current !== utterance) return;
      current.current = null;
      setStatus("Reprodução concluída.");
    };
    utterance.onerror = event => {
      if (current.current !== utterance) return;
      current.current = null;
      setStatus(event.error === "canceled" || event.error === "interrupted"
        ? "Reprodução interrompida." : "Voz local indisponível.");
    };
    setStatus("Reproduzindo…");
    current.current = utterance;
    speech.speak(utterance);
  }

  useEffect(() => {
    const changed = replyId !== undefined && replyId !== previousReply.current;
    previousReply.current = replyId;
    if (changed && announce && voiceAvailable && !current.current) speak("A resposta está pronta.");
  }, [replyId, announce, voiceAvailable, disabled, volume, rate, voiceId, speech]);

  return <section>
    <h2>Prévia de voz local</h2>
    {!nativeAvailable && voices.length === 0 && <p>Nenhuma voz local disponível. No Linux, instale eSpeak NG para reproduzir a prévia.</p>}
    {appearanceVoice && <p>Voz do Armário: {NATIVE_VOICES[appearanceVoice]} · eSpeak NG
      {!nativeAvailable && " (indisponível)"}.</p>}
    {!appearanceVoice && <label>Voz de {AVATAR_PRESETS[preset]} <select disabled={!nativeAvailable && voices.length === 0} value={voiceAvailable ? voiceId : ""} onChange={event => save({ voice: event.target.value })}>
      <option value="">Selecione uma voz</option>
      {nativeAvailable && Object.entries(NATIVE_VOICES).map(([id, label]) => <option key={id} value={`native:${id}`}>{label} · eSpeak NG</option>)}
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
        if (next === 0 && (current.current || nativeSession.current)) stop();
      }}/></label>
    <label><input type="checkbox" checked={announce} onChange={event => save({ announce: event.target.checked })}/>
      Anunciar conclusão da resposta</label>
    <button disabled={!reply?.trim()} onClick={() => setText((reply ?? "").slice(0, 500))}>
      Usar resposta do chat na prévia
    </button>
    <label>Texto da prévia <textarea maxLength={500} value={text} onChange={event => setText(event.target.value)}/></label>
    <button disabled={disabled || nativePlaying || !voiceAvailable || volume === 0 || !text.trim()} onClick={() => speak(text)}>Ouvir prévia</button>
    <button disabled={!nativePlaying && (!speech || voices.length === 0)} onClick={stop}>Parar áudio</button>
    {status && <p role="status">{status}</p>}
  </section>;
}
