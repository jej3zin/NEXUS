import {describe,it,expect} from "vitest";
import {parseChatSound,defaultChatSound} from "./chatSounds";
describe("chat sound preferences",()=>{
 it("retains default for missing or corrupt storage",()=>{
  expect(parseChatSound(null)).toEqual(defaultChatSound);
  expect(parseChatSound({volume:Infinity})).toEqual(defaultChatSound);
 });
 it("respects mute and clamps the volume",()=>{
  expect(parseChatSound({enabled:false,volume:900})).toEqual({enabled:false,volume:100});
  expect(parseChatSound({enabled:true,volume:-1})).toEqual({enabled:true,volume:0});
 });
});