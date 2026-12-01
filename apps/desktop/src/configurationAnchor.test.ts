import {describe, expect, it} from "vitest";
import {AVATAR_KEY} from "./avatarPreferences";
import {decodeAnchor, defaultAnchor, makeAnchor} from "./configurationAnchor";
import {activePresence, presenceProfiles} from "./spectralState";

describe("configuration anchors", () => {
  it("round-trips the allowlisted preferences without unrelated storage", () => {
    const store = new Map([
      [AVATAR_KEY, JSON.stringify({preset: "ana", nickname: "Nexus local"})],
      ["api-token", "test-only token"],
    ]);
    const snapshot = makeAnchor(115, {getItem: key => store.get(key) ?? null});
    const raw = JSON.stringify(snapshot);
    expect(raw).not.toContain("test-only token");
    expect(decodeAnchor(raw)).toEqual(snapshot);
    expect(decodeAnchor(JSON.stringify(defaultAnchor())).scale).toBe(100);
  });

  it("rejects corrupted and out-of-range fields", () => {
    const base = defaultAnchor();
    expect(() => decodeAnchor(JSON.stringify({...base, scale: 200}))).toThrow();
    expect(() => decodeAnchor(JSON.stringify({...base, avatar: {preset: "other", nickname: ""}}))).toThrow();
    expect(() => decodeAnchor(JSON.stringify({...base, spectral: {...base.spectral, speed: 120}}))).toThrow();
  });

  it("derives the active presence from effective presentation settings", () => {
    const base = defaultAnchor().spectral;
    expect(activePresence({...base, ...presenceProfiles.night})).toBe("Noturno");
    expect(activePresence({...base, ...presenceProfiles.night, speed: 30})).toBeUndefined();
  });
});
