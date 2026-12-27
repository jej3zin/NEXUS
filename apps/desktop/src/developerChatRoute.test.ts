import {describe,it,expect} from "vitest";
import {developerChatRoute,developerChatBlock} from "./developerChatRoute";

describe("Chat to Developer review boundary",()=>{
 it("routes only explicit commands directly and guards context without granting authority",()=>{
  const ctx={busy:false,reviewOpen:false,attachments:0,memory:false,embedding:false};
  const command={kind:"explicit",source:"Corrigir o bug\n  com teste."} as const;
  expect(developerChatRoute("/developer Corrigir o bug\n  com teste.")).toEqual(command);
  expect(developerChatRoute("  Developer: Corrigir o bug\n  com teste.")).toEqual(command);
  expect(developerChatBlock(command,ctx)).toBe("");
  for(const patch of [{busy:true},{reviewOpen:true},{attachments:1},{memory:true},{embedding:true}])
   expect(developerChatBlock(command,{...ctx,...patch})).not.toBe("");
  for(const source of ["","  ","x".repeat(16001)])
   expect(developerChatBlock({kind:"explicit",source},ctx)).not.toBe("");
  expect(developerChatRoute("/developer")).toEqual({kind:"explicit",source:""});
  expect(developerChatRoute("Implemente testes no backend.")).toEqual({kind:"suggested",source:"Implemente testes no backend."});
  for(const message of ["O que é Developer?","Como corrigir o código?","Corrija o código?","Não implemente o código.","`/developer teste`","/developers teste","Exemplo: Developer: teste","Corrija o código\nDeveloper: teste","Chat: Developer: teste"])
   expect(developerChatRoute(message)).toBeNull();
  expect(command).not.toHaveProperty("authorization_to_execute");
 });
});
