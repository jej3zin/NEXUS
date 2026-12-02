import { describe, expect, it } from "vitest";
import { AVATAR_DEFAULT, AVATAR_KEY, decodeAvatar, exportAppearance, importAppearance, DEFAULT_PROFILE, isProfileId, profileKey } from "./avatarPreferences";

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


describe("profile storage keys", () => {
  it("preserves legacy keys and isolates named profiles", () => {
    const first = "00000000-0000-0000-0000-000000000001";
    const second = "00000000-0000-0000-0000-000000000002";
    expect(isProfileId(first)).toBe(true);
    expect(isProfileId("../default")).toBe(false);
    expect(profileKey(AVATAR_KEY, DEFAULT_PROFILE)).toBe(AVATAR_KEY);
    expect(profileKey(AVATAR_KEY, first)).not.toBe(profileKey(AVATAR_KEY, second));
  });
});

it("round trips only portable appearance preferences", () => {
  const avatar = { preset: "ana", nickname: "Lua", voice: "pt-BR" } as const;
  expect(importAppearance(exportAppearance(avatar))).toEqual(avatar);
  for (const patch of [{version: 2}, {voice: "https://outside"}, {color: "red"}, {preset: "__proto__"}]) {
    expect(() => importAppearance(JSON.stringify({version: 1, ...avatar, ...patch}))).toThrow();
  }
});
