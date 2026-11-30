import {describe,it,expect} from "vitest";
import {defaults,evolutionMix,parsePreferences,resolveActivity} from "./spectralState";
describe("Foundation spectral contract",()=>{
 it("resolves live activity in approved priority",()=>{
  expect(resolveActivity({thinking:true,music:true,listening:true,speaking:true})).toBe("speaking");
  expect(resolveActivity({thinking:true,music:true,listening:true})).toBe("listening");
  expect(resolveActivity({researching:true,music:true})).toBe("music");
  expect(resolveActivity({thinking:true,researching:true})).toBe("researching");
  expect(resolveActivity({thinking:true})).toBe("thinking");
  expect(resolveActivity({})).toBe("active");
 });
 it("preserves 450/2000/550 ms and smooth endpoints",()=>{
  for(const [t,value] of [[-1,0],[0,0],[225,.5],[450,1],[2450,1],[2725,.5],[3000,0],[3001,0]]) expect(evolutionMix(t)).toBeCloseTo(value);
  expect(evolutionMix(449)).toBeGreaterThan(.999);
  expect(evolutionMix(2451)).toBeGreaterThan(.999);
  expect(evolutionMix(2999)).toBeLessThan(.001);
 });
 it("validates corrupted preferences and clamps bounds",()=>{
  expect(parsePreferences("invalid")).toEqual(defaults);
  expect(parsePreferences('{"environment":"Aurora","size":500,"motion":false,"speed":0}')).toMatchObject({environment:"Aurora",size:130,motion:false,speed:10});
  expect(parsePreferences('{"environment":"bad","brightness":"bad"}')).toEqual(defaults);
 });
});
