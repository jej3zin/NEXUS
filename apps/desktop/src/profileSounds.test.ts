import { describe, expect, it } from "vitest";
import { checkWave } from "./profileSounds";

function wave(count: number) {
  const bytes = new Uint8Array(44 + count * 2);
  const data = new DataView(bytes.buffer);
  for (const [offset, text] of [[0,"RIFF"],[8,"WAVE"],[12,"fmt "],[36,"data"]] as const)
    bytes.set(new TextEncoder().encode(text), offset);
  for (const [offset, value] of [[4,bytes.length-8],[16,16],[24,8000],[28,16000],[40,count*2]])
    data.setUint32(offset, value, true);
  for (const [offset, value] of [[20,1],[22,1],[32,2],[34,16]]) data.setUint16(offset, value, true);
  return bytes;
}

describe("local sound import", () => {
  it("accepts canonical mono PCM and limits duration before playback", () => {
    expect(checkWave(wave(16000))).toBe(8000);
    expect(() => checkWave(wave(16001))).toThrow();
  });
  it("rejects disguised and truncated audio", () => {
    const bytes = wave(8);
    bytes[20] = 3;
    expect(() => checkWave(bytes)).toThrow();
    expect(() => checkWave(wave(8).subarray(0,45))).toThrow();
  });
});
