// Optional telemetry fields preserve compatibility with older local backends.
export type Capacity = { total: number; free: number };
export type Filesystem = Capacity & { inodes_total?: number | null; inodes_free?: number | null };
export type AnimationSample = {
  cpu?: { logical: number | null; load: number[] | null; effective_logical?: number | null } | null;
  ram?: { total: number; available: number } | null;
  effective_ram?: { total: number; available: number } | null;
};

export function validCapacity(value: unknown, allowZero = false): value is Capacity {
  if (!value || typeof value !== "object") return false;
  const { total, free } = value as Partial<Capacity>;
  return typeof total === "number" && typeof free === "number" &&
    Number.isFinite(total) && Number.isFinite(free) &&
    total >= (allowZero ? 0 : 1) && free >= 0 && free <= total;
}

export function formatFree(value: unknown, noSwap = false): string {
  if (!validCapacity(value, noSwap)) return "Indisponível";
  if (noSwap && value.total === 0) return "Não configurada";
  const gib = (n: number) => (n / 1073741824).toFixed(1);
  return gib(value.free) + " / " + gib(value.total) + " GiB";
}

export function formatInodes(value: Filesystem | null | undefined): string {
  const total = value?.inodes_total, free = value?.inodes_free;
  if (!Number.isSafeInteger(total) || !Number.isSafeInteger(free) ||
      total == null || free == null || total <= 0 || free < 0 || free > total)
    return "Inodes indisponíveis";
  return "Inodes livres: " + free.toLocaleString("pt-BR") + " / " + total.toLocaleString("pt-BR");
}

// Animation quality only; never grants permission or changes admission policy.
export function animationScale(sample: AnimationSample | null | undefined): number {
  const logical = sample?.cpu?.logical, load = sample?.cpu?.load?.[0];
  // Legacy samples lack effective_ram. A present null means unknown,
  // not permission to assume the host RAM is available to the backend.
  const ram = sample && "effective_ram" in sample ? sample.effective_ram : sample?.ram;
  const effectiveCpu = sample?.cpu?.effective_logical;
  // Global load cannot establish low pressure inside a restricted cgroup
  // or affinity mask. Keep known global pressure, but cap animation quality
  // when the backend's visible CPU capacity is smaller or unknown.
  const cpuUncertain = sample?.cpu && "effective_logical" in sample.cpu &&
    !(typeof logical === "number" && typeof effectiveCpu === "number" &&
      Number.isFinite(effectiveCpu) && effectiveCpu > 0 && effectiveCpu === logical);
  const cpu = typeof logical === "number" && Number.isInteger(logical) && logical > 0 &&
    typeof load === "number" && Number.isFinite(load) && load >= 0 ? load / logical : null;
  const memory = ram && validCapacity({total: ram.total, free: ram.available}) ?
    ram.available / ram.total : null;
  if ((cpu !== null && cpu > .9) || (memory !== null && memory < .1)) return .25;
  if (cpuUncertain || cpu === null || memory === null || cpu > .65 || memory < .2) return .5;
  return 1;
}

/** Capacity for local simulation only. Never round fractional quotas up. */
export function placementCapacity(sample: AnimationSample) {
  const host = sample.cpu?.logical;
  const visible = sample.cpu && "effective_logical" in sample.cpu ? sample.cpu.effective_logical : host;
  const cpu = typeof host === "number" && Number.isSafeInteger(host) && host > 0 &&
    typeof visible === "number" && Number.isFinite(visible) && visible > 0 ?
    Math.floor(Math.min(host, visible)) : null;
  const ram = "effective_ram" in sample ? sample.effective_ram : sample.ram;
  const physical = sample.ram;
  const ramMib = ram && physical &&
    validCapacity({total: ram.total, free: ram.available}) &&
    validCapacity({total: physical.total, free: physical.available}) ?
    Math.floor(Math.min(ram.available, physical.available) / 1_048_576) : null;
  return {cpu, ramMib};
}
