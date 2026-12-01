import { describe, expect, it } from "vitest";
import { validLocalCollection } from "./localCollection";

type Item = { id: string; title: string };
function isItem(value: unknown): value is Item {
  return value !== null && typeof value === "object" && "id" in value &&
    typeof value.id === "string" && "title" in value && typeof value.title === "string";
}

describe("Workspace collection identities", () => {
  const one = { id: "a", title: "A" };
  it("accepts valid unique identities within the collection limit", () => {
    expect(validLocalCollection([], 2, isItem)).toBe(true);
    expect(validLocalCollection([one, { id: "b", title: "B" }], 2, isItem)).toBe(true);
  });
  it("rejects malformed, duplicate, empty and oversized identities", () => {
    expect(validLocalCollection([one, { ...one, title: "B" }], 2, isItem)).toBe(false);
    expect(validLocalCollection([{ ...one, id: "" }], 2, isItem)).toBe(false);
    expect(validLocalCollection([{ ...one, id: "x".repeat(65) }], 2, isItem)).toBe(false);
    expect(validLocalCollection([{ id: 1, title: "A" }], 2, isItem)).toBe(false);
    expect(validLocalCollection([one], 0, isItem)).toBe(false);
  });
});
