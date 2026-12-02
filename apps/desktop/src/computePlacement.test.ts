import { describe, expect, it } from "vitest";
import { planPlacement } from "./computePlacement";

describe("compute placement", () => {
  const local = { id: "local", name: "Local", cpu: 4, ramMib: 1024, gpuMib: null };
  const declared = { id: "other", name: "Declarado", cpu: 8, ramMib: 2048, gpuMib: 2048 };
  const request = { cpu: 2, ramMib: 512, gpuMib: 0 };

  it("prefers local placement when the request fits", () => {
    expect(planPlacement(local, [declared], request, true).recommended).toEqual(local);
  });

  it("explains unknown capacity and requires opt-in for declared nodes", () => {
    const gpuRequest = { ...request, gpuMib: 1024 };
    const preview = planPlacement(local, [declared], gpuRequest, false);
    expect(preview.recommended).toBeNull();
    expect(preview.assessments[0].issues).toEqual([{ resource: "gpuMib", required: 1024, available: null }]);
    expect(preview.assessments[1].included).toBe(false);
    expect(planPlacement(local, [declared], gpuRequest, true).recommended).toEqual(declared);
  });
});
