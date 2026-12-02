import { describe, expect, it, vi } from "vitest";
import { localRecognizer } from "./LocalDictation";

class Recognizer extends EventTarget {
  lang = "";
  start = vi.fn();
  stop = vi.fn();
  abort = vi.fn();
}

describe("local speech recognizer", () => {
  it("rejects unavailable and remote-only recognition", () => {
    expect(localRecognizer({})).toBeUndefined();
    expect(localRecognizer({
      SpeechRecognition: Recognizer as unknown as NonNullable<Parameters<typeof localRecognizer>[0]["SpeechRecognition"]>,
    })).toBeUndefined();
  });

  it("requires local processing before exposing a recognizer", () => {
    class LocalRecognizer extends Recognizer {
      processLocally = false;
    }
    const recognition = localRecognizer({ SpeechRecognition: LocalRecognizer });
    expect(recognition?.processLocally).toBe(true);
    expect(recognition?.start).not.toHaveBeenCalled();
  });
});
