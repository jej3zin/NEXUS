export const channels = { interaction: "Interações do chat", notice: "Notificações", completion: "Conclusões" } as const;
export type Channel = keyof typeof channels;
export const maxWaveSize = 44 + 48000 * 2 * 2;
const key = (channel: Channel) => "nexus.sound.wave.v1." + channel;

// Accept a single uncompressed mono PCM track, without ancillary chunks or metadata.
export function checkWave(bytes: Uint8Array) {
  if (bytes.length <= 44 || bytes.length > maxWaveSize) throw Error("Tamanho de áudio inválido.");
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const tag = (i: number) => String.fromCharCode(...bytes.subarray(i, i + 4));
  const rate = view.getUint32(24, true);
  if (tag(0) !== "RIFF" || tag(8) !== "WAVE" || tag(12) !== "fmt " || tag(36) !== "data" ||
      view.getUint32(4, true) !== bytes.length - 8 || view.getUint32(16, true) !== 16 ||
      view.getUint16(20, true) !== 1 || view.getUint16(22, true) !== 1 || rate < 8000 || rate > 48000 ||
      view.getUint32(28, true) !== rate * 2 || view.getUint16(32, true) !== 2 || view.getUint16(34, true) !== 16 ||
      view.getUint32(40, true) !== bytes.length - 44 || bytes.length % 2 || bytes.length - 44 > rate * 4)
    throw Error("Use WAV PCM mono de 16 bits, até dois segundos.");
  return rate;
}

export function saveWave(channel: Channel, bytes: Uint8Array) {
  checkWave(bytes);
  let raw = "";
  for (let offset = 0; offset < bytes.length; offset += 8192)
    raw += String.fromCharCode(...bytes.subarray(offset, offset + 8192));
  localStorage.setItem(key(channel), btoa(raw));
}
export function resetWave(channel: Channel) { localStorage.removeItem(key(channel)); }
export function soundVolume() {
  try {
    const raw = localStorage.getItem("nexus.sound.volume.v1");
    const value = raw === null ? 100 : Number(raw);
    return Number.isInteger(value) && value >= 0 && value <= 100 ? value : 100;
  } catch { return 100; }
}
export function setSoundVolume(value: number) { localStorage.setItem("nexus.sound.volume.v1", String(value)); }

let context: AudioContext | undefined;
export function playWave(channel: Channel, volume: number): boolean {
  if (!volume) return true;
  try {
    const raw = localStorage.getItem(key(channel));
    if (!raw || raw.length > 4 * Math.ceil(maxWaveSize / 3)) return false;
    const bytes = Uint8Array.from(atob(raw), c => c.charCodeAt(0));
    const rate = checkWave(bytes);
    const ctx = context ??= new AudioContext();
    const buffer = ctx.createBuffer(1, (bytes.length - 44) / 2, rate);
    const samples = buffer.getChannelData(0);
    const data = new DataView(bytes.buffer, 44);
    for (let i = 0; i < samples.length; i++) samples[i] = data.getInt16(2 * i, true) / 32768;
    const src = ctx.createBufferSource();
    const gain = ctx.createGain();
    gain.gain.value = volume / 100;
    src.buffer = buffer;
    src.connect(gain).connect(ctx.destination);
    src.onended = () => { src.disconnect(); gain.disconnect(); };
    void ctx.resume().then(() => src.start()).catch(() => { src.disconnect(); gain.disconnect(); });
    return true;
  } catch { return false; }
}
