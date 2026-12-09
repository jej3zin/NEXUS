import {describe,it,expect} from "vitest";
import {voiceTurnAllowed,type VoiceTurn} from "./voiceTurn";

describe("authorized local voice turn",()=>{
 it("submits only the captured utterance under the original visible chat context",()=>{
  const turn:VoiceTurn={text:"Olá NEXUS",session:"one",model:"fixture",routing:null};
  const context={visible:true,session:"one",model:"fixture",routing:null,busy:false,draft:"",attachments:0,useMemory:false,synthesis:true};
  expect(voiceTurnAllowed(turn,context)).toBe(true);
  for(const change of [{visible:false},{session:"two"},{model:"other"},{model:""},{busy:true},{draft:"old"},{attachments:1},{useMemory:true},{synthesis:false}]){
   expect(voiceTurnAllowed(turn,{...context,...change})).toBe(false);
  }
  expect(voiceTurnAllowed({...turn,text:"   "},context)).toBe(false);
  expect(voiceTurnAllowed({...turn,text:"x".repeat(4001)},context)).toBe(false);
 });
});
