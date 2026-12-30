import {describe, expect, it} from "vitest";
import {askOffline, offlineBlock} from "./offlineQuestion";

const ok = {source:"local_operational_facts", inference:false, authorization_to_execute:false, answer:"Local"};
describe("operational questions without model", () => {
  it("only forwards a bounded question", async () => {
    expect(await askOffline(" Você tem voz? ", async q => {
      expect(q).toBe("Você tem voz?");
      return ok;
    }, () => false)).toBe("Local");
    expect(offlineBlock("á".repeat(400),0,false,false,false)).toBe("");
    expect(offlineBlock("á".repeat(401),0,false,false,false)).toBeTruthy();
  });
  it("never drops requested context", () => {
    for (const flags of [[1,false,false,false],[0,true,false,false],
      [0,false,true,false],[0,false,false,true]] as const)
      expect(offlineBlock("Pergunta",flags[0],flags[1],flags[2],flags[3])).toBeTruthy();
  });
  it("discards late responses and rejects unsafe replies", async () => {
    let canceled = false;
    expect(await askOffline("Pergunta",async () => {canceled=true;return ok;},()=>canceled)).toBeNull();
    for (const value of [null,{...ok,inference:true},{...ok,authorization_to_execute:true},
      {...ok,source:"other"},{...ok,answer:" "}])
      await expect(askOffline("Pergunta",async()=>value,()=>false)).rejects.toThrow();
  });
});
