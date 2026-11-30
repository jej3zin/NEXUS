import { describe, expect, it } from "vitest";
import { AVATAR_DEFAULT, decodeAvatar } from "./avatarPreferences";

describe("avatar preferences", () => {
  it("accepts only supported preset and nickname data", () => {
    expect(decodeAvatar('{"preset":"ana","nickname":"Lua","color":"red","name":"Other"}')).toEqual({
      preset: "ana",
      nickname: "Lua",
    });
  });

  it("preserves only supported appearance voice identifiers", () => {
    expect(decodeAvatar('{"preset":"ana","nickname":"Lua","voice":"pt-BR+m3"}')).toEqual({
      preset: "ana", nickname: "Lua", voice: "pt-BR+m3",
    });
    expect(decodeAvatar('{"preset":"ana","nickname":"Lua","voice":"external"}')).toEqual({
      preset: "ana", nickname: "Lua",
    });
  });

  it("uses the default for invalid stored preferences", () => {
    for (const value of [null, "[", '{"preset":"other","nickname":""}', '{"preset":"arthur","nickname":42}']) {
      expect(decodeAvatar(value)).toEqual(AVATAR_DEFAULT);
    }
  });
});
