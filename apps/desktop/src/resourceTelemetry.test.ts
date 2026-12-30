import { describe, expect, it } from "vitest";
import { placementCapacity, animationScale, formatFree, formatInodes, validCapacity } from "./resourceTelemetry";

describe("resource telemetry", () => {
  it("distinguishes absent, invalid, exhausted and unconfigured capacity", () => {
    expect(formatFree(undefined)).toBe("Indisponível");
    expect(formatFree({total: 0, free: 0}, true)).toBe("Não configurada");
    expect(formatFree({total: 0, free: 0})).toBe("Indisponível");
    expect(formatFree({total: 1073741824, free: 0})).toBe("0.0 / 1.0 GiB");
    expect(validCapacity({total: 1, free: 2})).toBe(false);
    expect(validCapacity({total: Infinity, free: 0})).toBe(false);
    expect(validCapacity({total: 1, free: -1})).toBe(false);
  });

  it("distinguishes exhausted inodes from missing or malformed samples", () => {
    expect(formatInodes({total: 10, free: 5, inodes_total: 10, inodes_free: 0})).toBe("Inodes livres: 0 / 10");
    expect(formatInodes(undefined)).toBe("Inodes indisponíveis");
    expect(formatInodes({total: 10, free: 5, inodes_total: 10, inodes_free: 11})).toBe("Inodes indisponíveis");
  });

  it("uses conservative animation quality when resource data is unknown", () => {
    expect(animationScale(null)).toBe(.5);
    expect(animationScale({cpu: {logical: 4, load: []}, ram: {total: 100, available: 80}})).toBe(.5);
    expect(animationScale({cpu: {logical: 4, load: [0]}, ram: null})).toBe(.5);
    expect(animationScale({cpu: {logical: 0, load: [0]}, ram: {total: 100, available: 101}})).toBe(.5);
  });

  it("prioritizes known pressure even with incomplete data", () => {
    expect(animationScale({cpu: {logical: 4, load: [4]}, ram: null})).toBe(.25);
    expect(animationScale({cpu: null, ram: {total: 100, available: 5}})).toBe(.25);
    expect(animationScale({cpu: {logical: 4, load: [3]}, ram: {total: 100, available: 80}})).toBe(.5);
    expect(animationScale({cpu: {logical: 4, load: [1]}, ram: {total: 100, available: 80}})).toBe(1);
  });
  it("uses effective resources without falling back to host capacity", () => {
    const cpu = {logical: 16, load: [1]};
    const ram = {total: 100, available: 80};
    expect(animationScale({cpu: {...cpu, effective_logical: .5}, ram})).toBe(.5);
    expect(animationScale({cpu: {...cpu, effective_logical: null}, ram})).toBe(.5);
    expect(animationScale({cpu: {...cpu, effective_logical: -1}, ram})).toBe(.5);
    expect(animationScale({cpu, ram, effective_ram: {total: 100, available: 5}})).toBe(.25);
    expect(animationScale({cpu, ram, effective_ram: null})).toBe(.5);
    expect(animationScale({cpu: {...cpu, load: [16], effective_logical: .5}, ram})).toBe(.25);
    expect(animationScale({cpu: {...cpu, effective_logical: 16}, ram})).toBe(1);
    expect(animationScale({cpu, ram})).toBe(1);
  });
});

it("limits local placement to visible resources without reviving unknown capacity", () => {
  const cpu = {logical: 16, load: [1]};
  const ram = {total: 8 * 2**30, available: 4 * 2**30};
  expect(placementCapacity({cpu, ram})).toEqual({cpu: 16, ramMib: 4096});
  expect(placementCapacity({cpu: {...cpu, effective_logical: .5}, ram,
    effective_ram: {...ram, available: 128 * 2**20}})).toEqual({cpu: 0, ramMib: 128});
  expect(placementCapacity({cpu: {...cpu, effective_logical: null}, ram,
    effective_ram: null})).toEqual({cpu: null, ramMib: null});
});
