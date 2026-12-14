import {describe, it, expect} from "vitest";
import {parseUpdateStatus, observationLabel} from "./localUpdateStatus";

describe("Local CI read-only observation", () => {
  it("distinguishes candidates, expired evidence and invalid authority", () => {
    const local = {
      state: "review_required",
      checked_at: new Date().toISOString(),
      stale: false,
      dirty: false,
      base_sha: "a".repeat(40),
      head_sha: "b".repeat(40),
      update_available: true,
      network_requested: false
    };
    const raw = {
      local,
      remote: {state: "unavailable"},
      automatic_installation_enabled: false
    };

    const result = parseUpdateStatus(raw);
    expect(observationLabel(result.local)).toContain("revisão necessária");
    expect(observationLabel(result.remote)).toContain("indisponível");

    expect(observationLabel(parseUpdateStatus({
      ...raw, local: {...local, stale: true}
    }).local)).toBe("Relatório vencido");

    expect(observationLabel(parseUpdateStatus({
      ...raw, local: {...local, dirty: true}
    }).local)).toContain("Workspace com alterações");

    expect(() => parseUpdateStatus({
      ...raw, automatic_installation_enabled: true
    })).toThrow();

    expect(() => parseUpdateStatus({
      ...raw, local: {...local, head_sha: local.base_sha}
    })).toThrow();
  });
});
