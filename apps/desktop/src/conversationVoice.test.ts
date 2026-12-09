import {describe, expect, it} from "vitest";
import {conversationVoice} from "./avatarPreferences";

describe("Brazilian Portuguese conversation voice", () => {
  it("retains Portuguese voice variants", () => {
    expect(conversationVoice({preset:"ana",nickname:"",voice:"pt-BR+f3"})).toBe("pt-BR+f3");
    expect(conversationVoice({preset:"arthur",nickname:"",voice:"pt-BR"})).toBe("pt-BR");
  });
  it("uses the avatar Portuguese voice instead of foreign study preferences", () => {
    expect(conversationVoice({preset:"ana",nickname:"",voice:"en-US"})).toBe("pt-BR+f3");
    expect(conversationVoice({preset:"arthur",nickname:"",voice:"es"})).toBe("pt-BR+m3");
    expect(conversationVoice({preset:"spectral",nickname:"",voice:"en-US"})).toBe("pt-BR");
    expect(conversationVoice({preset:"spectral",nickname:""})).toBe("pt-BR");
  });
});
