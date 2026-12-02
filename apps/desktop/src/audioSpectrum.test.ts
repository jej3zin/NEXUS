import {describe,it,expect} from "vitest";
import {frequencyBands,publishVoiceLevel,readVoiceLevel,subscribeVoiceLevel} from "./audioSpectrum";
describe("real spectral bands",()=>{
 it("isolates a low-frequency peak from mids and highs",()=>{
  const data=new Uint8Array(2048);
  data[8]=255; // 86.13 Hz at 44.1kHz, 4096-point FFT
  const bands=frequencyBands(data,44100,4096);
  expect(bands).toHaveLength(48);
  expect(Math.max(...bands.slice(0,8))).toBe(1);
  expect(Math.max(...bands.slice(8))).toBe(0);
 });
 it("does not expand the bass ring on high-frequency audio",()=>{
  const data=new Uint8Array(2048);data[1000]=255;
  const bands=frequencyBands(data,48000,4096);
  expect(Math.max(...bands.slice(0,8))).toBe(0);
  expect(Math.max(...bands.slice(32))).toBe(1);
 });
 it("notifies only voice subscribers and resets to silence",()=>{
  publishVoiceLevel(0);let events=0;
  const unsubscribe=subscribeVoiceLevel(()=>events++);
  publishVoiceLevel(.5);publishVoiceLevel(.505);publishVoiceLevel(0);
  expect(events).toBe(2);expect(readVoiceLevel()).toBe(0);unsubscribe();
 });
});