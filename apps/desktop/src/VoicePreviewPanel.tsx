import { useEffect, useState } from "react";

export function VoicePreviewPanel() {
  const [voices, setVoices] = useState<SpeechSynthesisVoice[]>([]);
  const [voiceId, setVoiceId] = useState("");
  const [text, setText] = useState("");
  const [status, setStatus] = useState("");
  const speech = window.speechSynthesis;

  useEffect(() => {
    if (!speech) return;
    const refresh = () => setVoices(speech.getVoices().filter(voice => voice.localService));
    refresh();
    speech.addEventListener("voiceschanged", refresh);
    return () => {
      speech.removeEventListener("voiceschanged", refresh);
      speech.cancel();
    };
  }, [speech]);

  function speak() {
    const voice = speech?.getVoices().find(item => item.localService && item.voiceURI === voiceId);
    if (!voice || !text.trim()) return;
    speech.cancel();
    const utterance = new SpeechSynthesisUtterance(text.trim());
    utterance.voice = voice;
    utterance.lang = voice.lang;
    utterance.onend = () => setStatus("Reprodução concluída.");
    utterance.onerror = event => {
      if (event.error !== "canceled" && event.error !== "interrupted") setStatus("Voz local indisponível.");
    };
    setStatus("Reproduzindo…");
    speech.speak(utterance);
  }

  return <section>
    <h2>Prévia de voz local</h2>
    {voices.length === 0 && <p>Nenhuma voz local disponível neste sistema.</p>}
    <label>Voz instalada <select value={voiceId} onChange={event => setVoiceId(event.target.value)}>
      <option value="">Selecione uma voz</option>
      {voices.map(voice => <option key={voice.voiceURI} value={voice.voiceURI}>{voice.name} ({voice.lang})</option>)}
    </select></label>
    <label>Texto da prévia <textarea maxLength={500} value={text} onChange={event => setText(event.target.value)}/></label>
    <button disabled={!voices.some(voice => voice.voiceURI === voiceId) || !text.trim()} onClick={speak}>Ouvir prévia</button>
    <button disabled={!speech} onClick={() => { speech?.cancel(); setStatus("Reprodução interrompida."); }}>Parar áudio</button>
    {status && <p role="status">{status}</p>}
  </section>;
}
