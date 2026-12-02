import {afterEach,beforeEach,describe,expect,it,vi} from "vitest";
const {invoke}=vi.hoisted(()=>({invoke:vi.fn()}));
vi.mock("@tauri-apps/api/core",()=>({invoke}));
import {authorizeInput,verifyInput,watchInput} from "./localInputGuard";

const observation={allowed:true,epoch:3,instance:"a".repeat(32)};
beforeEach(()=>{invoke.mockReset();vi.useFakeTimers();vi.stubGlobal("window",globalThis);});
afterEach(()=>{vi.useRealTimers();vi.unstubAllGlobals();});
describe("local input Guardian",()=>{
 it("rejects malformed or denied authorization",async()=>{
  invoke.mockResolvedValueOnce({...observation,allowed:false}).mockResolvedValueOnce({...observation,epoch:-1}).mockResolvedValueOnce(observation);
  await expect(authorizeInput("voice.capture")).rejects.toThrow();
  await expect(authorizeInput("voice.capture")).rejects.toThrow();
  await expect(authorizeInput("voice.capture")).resolves.toEqual(observation);
 });
 it("fails closed on denied or unreachable verification",async()=>{
  invoke.mockResolvedValueOnce(false).mockRejectedValueOnce(new Error("offline"));
  await expect(verifyInput("camera.preview",observation)).resolves.toBe(false);
  await expect(verifyInput("camera.preview",observation)).resolves.toBe(false);
 });
 it("stops monitoring immediately when revoked",async()=>{
  invoke.mockResolvedValueOnce(true).mockResolvedValueOnce(false);
  const revoke=vi.fn();const stop=watchInput("voice.speak",observation,revoke);
  await vi.advanceTimersByTimeAsync(1500);
  expect(revoke).toHaveBeenCalledTimes(1);
  expect(invoke).toHaveBeenCalledTimes(2);stop();
 });
 it("does not revoke a later operation when an old poll finishes",async()=>{
  let finish:(value:boolean)=>void=()=>{};
  invoke.mockImplementationOnce(()=>new Promise<boolean>(resolve=>{finish=resolve;}));
  const revoke=vi.fn();const stop=watchInput("screen.capture",observation,revoke);
  await vi.advanceTimersByTimeAsync(500);stop();finish(false);
  await vi.advanceTimersByTimeAsync(1000);
  expect(revoke).not.toHaveBeenCalled();
 });
});