import { describe, expect, it } from "vitest";
import { entryKey, parseVaultScanPage, type VaultScanEntry } from "./workspaceVaultMonitor";
const base = "a".repeat(64);
function entry(n: number): VaultScanEntry {
  const id = "00000000-0000-4000-8000-" + String(n).padStart(12, "0");
  return { id, base_digest: base, filename: "workspace-" + id + "-" + base + ".md",
    title: "Nota", archived: false, status: "conflict" };
}
describe("vault monitor page contract", () => {
  it("accepts ordered bounded pages", () => {
    const entries = Array.from({ length: 50 }, (_, i) => entry(i));
    const cursor = entryKey(entries[49]);
    expect(parseVaultScanPage({ entries, next_cursor: cursor }, "").entries.length).toBe(50);
    expect(parseVaultScanPage({ entries: [entry(50)], next_cursor: null }, cursor).next_cursor).toBeNull();
  });
  it("rejects unsafe, duplicated, stale or malformed metadata", () => {
    for (const entries of [[entry(1), entry(1)], [entry(2), entry(1)],
      [{ ...entry(1), filename: "../secret" }], [{ ...entry(1), status: "unknown" }],
      Array.from({ length: 51 }, (_, i) => entry(i))]) {
      expect(() => parseVaultScanPage({ entries, next_cursor: null }, "")).toThrow();
    }
    expect(() => parseVaultScanPage({ entries: [entry(1)], next_cursor: entryKey(entry(1)) }, "")).toThrow();
    expect(() => parseVaultScanPage({ entries: [entry(1)], next_cursor: null }, entryKey(entry(1)))).toThrow();
  });
});
