import {describe,it,expect} from "vitest";
import {parseCapabilityCatalog,parseDot,parseDots,dotStatus} from "./unifiedCapabilities";
const digest="a".repeat(64),name="local-model",identity=name+"@"+digest;
const availability={areas:[{agents:["planner","archivist","reviewer","developer"].map(name=>({name,effective:true,implemented:name!=="developer"}))}]};
const model={name,digest};
const models={provider:"ollama",installed:[model],profiles:[{identity,profile:model,revision:1}]};
const skills=[{slug:"normalize",version:1,state:"approved",active:true,dependencies_ready:true}];
const dot={id:"12345678-1234-1234-1234-123456789abc",label:"Meu Dot",agent:"planner",provider:"ollama",model:identity,skill:"normalize@1"};
describe("unified capability references",()=>{
 it("projects bounded canonical catalogs and rejects malformed or ambiguous identities",()=>{
  const catalog=parseCapabilityCatalog(availability,models,skills,"ollama");
  expect(catalog.models).toEqual([{...model,id:identity,reviewed:true}]);
  expect(catalog.skills[0].ready).toBe(true);
  expect(catalog.agents).toHaveLength(4);
  for(const bad of [{...models,provider:"localai"},{...models,installed:[model,model]},{...models,installed:[{...model,digest:"bad"}]},{...models,profiles:[{identity:"wrong",profile:model,revision:1}]}])
   expect(()=>parseCapabilityCatalog(availability,bad,skills,"ollama")).toThrow();
  expect(()=>parseCapabilityCatalog({areas:[]},models,skills,"ollama")).toThrow();
  expect(()=>parseCapabilityCatalog(availability,models,[...skills,...skills],"ollama")).toThrow();
 });
 it("stores references only; detects digest/provider/skill drift, missing review and disabled agent",()=>{
  const saved=parseDot(dot);
  expect(parseDots([saved])).toEqual([saved]);
  for(const bad of [{...dot,authorization_to_execute:true},{...dot,provider:"remote"},{...dot,model:"local-model"},{...dot,skill:"normalize@01"},{...dot,agent:"guardian"}])
   expect(()=>parseDot(bad)).toThrow();
  expect(()=>parseDots([dot,dot])).toThrow();
  expect(()=>parseDots(Array(13).fill(dot))).toThrow();
  const catalog=parseCapabilityCatalog(availability,models,skills,"ollama");
  expect(dotStatus(saved,catalog)).toEqual([]);
  expect(dotStatus(saved,{...catalog,provider:"localai"})).toContain("Consulte o provedor do Dot");
  expect(dotStatus(saved,{...catalog,models:[{...catalog.models[0],id:name+"@"+"b".repeat(64)}]})).toContain("Identidade do modelo ausente ou alterada");
  expect(dotStatus(saved,{...catalog,models:[{...catalog.models[0],reviewed:false}]})).toContain("Modelo sem perfil revisado");
  expect(dotStatus(saved,{...catalog,skills:[{...catalog.skills[0],ready:false}]})).toContain("Habilidade inativa, indisponível ou alterada");
  expect(dotStatus(saved,{...catalog,agents:catalog.agents.map(a=>({...a,effective:false}))})).toContain("Especialista indisponível");
  expect(dotStatus({...saved,agent:"developer"},catalog)).toContain("Fila do especialista não integrada");
 });
});
