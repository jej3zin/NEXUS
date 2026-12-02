import { useState } from "react";
import { channels, maxWaveSize, playWave, resetWave, saveWave, setSoundVolume, soundVolume, type Channel } from "./profileSounds";

export function ProfileSoundPanel() {
  const [channel, setChannel] = useState<Channel>("interaction");
  const [volume, setVolume] = useState(soundVolume);
  const [licensed, setLicensed] = useState(false);
  const [status, setStatus] = useState("");
  return <details><summary>Efeitos sonoros da sessão</summary>
    <label>Volume dos efeitos <input type="range" min="0" max="100" value={volume} onChange={e => {
      const next = Number(e.target.value);
      try { setSoundVolume(next); setVolume(next); } catch { setStatus("Falha ao salvar o volume."); }
    }}/><output>{volume}%</output></label>
    <label>Categoria <select value={channel} onChange={e => { setChannel(e.target.value as Channel); setStatus(""); setLicensed(false); }}>
      {Object.entries(channels).map(([id, label]) => <option key={id} value={id}>{label}</option>)}
    </select></label>
    <label><input type="checkbox" checked={licensed} onChange={e => setLicensed(e.target.checked)}/>Tenho permissão para usar este áudio.</label>
    <label>Importar WAV mono de 16 bits, até 2 segundos <input type="file" accept=".wav" disabled={!licensed} onChange={async e => {
      const file = e.target.files?.[0];
      e.target.value = "";
      if (!file || !licensed) return;
      try {
        if (file.size > maxWaveSize) throw Error();
        saveWave(channel, new Uint8Array(await file.arrayBuffer()));
        setStatus("Som salvo em " + channels[channel] + ".");
      } catch { setStatus("Falha ao importar. Confira o formato e o espaço disponível."); }
    }}/></label>
    <button onClick={() => setStatus(volume && playWave(channel, volume) ? "Prévia solicitada." : "Verifique o volume e se há um som importado.")}>Ouvir som importado</button>
    <button onClick={() => { try { resetWave(channel); setStatus("Som padrão restaurado."); } catch { setStatus("Falha ao restaurar."); } }}>Restaurar som padrão</button>
    {status && <p role="status">{status}</p>}
  </details>;
}
