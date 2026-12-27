import {describe,it,expect} from "vitest";
import {beginDotOperation,finishDotOperation,readDotActivity,observedDotPhase} from "./dotActivity";
import type {Dot} from "./unifiedCapabilities";
const dot:Dot={id:"12345678-1234-1234-1234-123456789abc",label:"Revisor",agent:"reviewer",provider:"ollama",model:"model@"+ "a".repeat(64),skill:null};
describe("observed Dot activity",()=>{
 it("does not infer availability, preserves exact reference and rejects late review cleanup",()=>{
  expect(observedDotPhase(dot,new Map())).toBe("unknown");
  const review=beginDotOperation(dot,"awaiting");expect(observedDotPhase(dot)).toBe("awaiting");
  const task=beginDotOperation(dot,"working");finishDotOperation(review,"unknown");
  expect(observedDotPhase(dot)).toBe("working");
  expect(observedDotPhase({...dot,label:"alterado"})).toBe("unknown");
  finishDotOperation(task,"completed");expect(observedDotPhase(dot)).toBe("completed");
 });
 it("does not report success on error or abandoned review",()=>{
  const review=beginDotOperation(dot,"awaiting");finishDotOperation(review,"unknown");expect(observedDotPhase(dot)).toBe("unknown");
  const task=beginDotOperation(dot,"working");finishDotOperation(task,"unconfirmed");expect(observedDotPhase(dot)).toBe("unconfirmed");
  const next=beginDotOperation(dot,"working");finishDotOperation(task,"completed");expect(observedDotPhase(dot,readDotActivity())).toBe("working");finishDotOperation(next,"unconfirmed");
 });
});
