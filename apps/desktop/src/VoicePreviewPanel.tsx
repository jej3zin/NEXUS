import { useEffect, useRef, useState } from "react";

export function VoicePreviewPanel({ reply }: { reply?: string }) {
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);
  const [voiceId, setVoiceId] = useState("");
  const [text, setText] = useState("");
  const [status, setStatus] = useState("");
  const [rate, setRate] = useState(1);
  const speech = window.speechSynthesis;
  const current = useRef<SpeechSynthesisUtterance | null>(null);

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

  function speak() {
    const voice = speech?.getVoices().find(item => item.localService && item.voiceURI === voiceId);
    if (!voice || !text.trim()) return;
    current.current = null;
    speech.cancel();
    const utterance = new SpeechSynthesisUtterance(text.trim());
    utterance.voice = voice;
    utterance.lang = voice.lang;
    utterance.rate = rate;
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

  return <section>
    <h2>Prévia de voz local</h2>
    {voices.length === 0 && <p>Nenhuma voz local detectada pelo WebView. A reprodução depende de uma voz do sistema reconhecida pelo NEXUS.</p>}
    <label>Voz instalada <select disabled={voices.length === 0} value={voiceId} onChange={event => setVoiceId(event.target.value)}>
      <option value="">Selecione uma voz</option>
      {voices.map(voice => <option key={voice.voiceURI} value={voice.voiceURI}>{voice.name} ({voice.lang})</option>)}
    </select></label>
    <label>Velocidade da voz <select value={rate} onChange={event => setRate(Number(event.target.value))}>
      <option value={0.8}>Lenta</option>
      <option value={1}>Normal</option>
      <option value={1.2}>Rápida</option>
    </select></label>
    <button disabled={!reply?.trim()} onClick={() => setText((reply ?? "").slice(0, 500))}>
      Usar resposta do chat na prévia
    </button>
    <label>Texto da prévia <textarea maxLength={500} value={text} onChange={event => setText(event.target.value)}/></label>
    <button disabled={!voices.some(voice => voice.voiceURI === voiceId) || !text.trim()} onClick={speak}>Ouvir prévia</button>
    <button disabled={!speech || voices.length === 0} onClick={() => { current.current = null; speech?.cancel(); setStatus("Reprodução interrompida."); }}>Parar áudio</button>
    {status && <p role="status">{status}</p>}
  </section>;
}
