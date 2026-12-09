import {describe,it,expect} from "vitest";
import {defaults,evolutionMix,parsePreferences,resolveActivity,resolveUpdatePhase} from "./spectralState";
describe("Foundation spectral contract",()=>{
 it("resolves live activity in approved priority",()=>{
  expect(resolveActivity({thinking:true,music:true,listening:true,speaking:true})).toBe("speaking");
  expect(resolveActivity({thinking:true,music:true,listening:true})).toBe("listening");
  expect(resolveActivity({researching:true,music:true})).toBe("music");
  expect(resolveActivity({thinking:true,researching:true})).toBe("researching");
  expect(resolveActivity({thinking:true})).toBe("thinking");
  expect(resolveActivity({})).toBe("active");
 });
 it("keeps gold for a real installation until its matching terminal event, independent of time",()=>{
  const event=(id:number,event:string,head_sha="b")=>({id,event,base_sha:"a",head_sha});
  const started=event(3,"installation_started");
  const backup=event(4,"backup_created");
  expect(resolveUpdatePhase([event(1,"approved"),event(2,"backup_created")])).toBe("idle");
  expect(evolutionMix(resolveUpdatePhase([started]))).toBe(1);
  expect(evolutionMix(resolveUpdatePhase([event(5,"deployed","c"),backup,started]))).toBe(1);
  expect(evolutionMix(resolveUpdatePhase([event(5,"deployed"),backup,started]))).toBe(0);
  for(const terminal of ["rolled_back","blocked","cancelled"]){
   const phase=resolveUpdatePhase([event(5,terminal),started]);
   expect(phase).toBe("failed");expect(evolutionMix(phase)).toBe(0);
  }
  expect(resolveUpdatePhase([event(8,"installation_started"),event(5,"deployed"),started])).toBe("updating");
  expect(resolveUpdatePhase([])).toBe("idle");
  expect(resolveUpdatePhase([], "updating")).toBe("updating");
 });
 it("validates corrupted preferences and clamps bounds",()=>{
  expect(parsePreferences("invalid")).toEqual(defaults);
  expect(parsePreferences('{"environment":"Aurora","size":500,"motion":false,"speed":0}')).toMatchObject({environment:"Aurora",size:130,motion:false,speed:10});
  expect(parsePreferences('{"environment":"bad","brightness":"bad"}')).toEqual(defaults);
 });
});
