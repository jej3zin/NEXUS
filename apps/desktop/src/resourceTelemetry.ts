// Optional telemetry fields preserve compatibility with older local backends.
export type Capacity = { total: number; free: number };
export type Filesystem = Capacity & { inodes_total?: number | null; inodes_free?: number | null };
export type AnimationSample = {
  cpu?: { logical: number | null; load: number[] | null } | null;
  ram?: { total: number; available: number } | null;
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
  const ram = sample?.ram;
  const cpu = typeof logical === "number" && Number.isInteger(logical) && logical > 0 &&
    typeof load === "number" && Number.isFinite(load) && load >= 0 ? load / logical : null;
  const memory = ram && validCapacity({total: ram.total, free: ram.available}) ?
    ram.available / ram.total : null;
  if ((cpu !== null && cpu > .9) || (memory !== null && memory < .1)) return .25;
  if (cpu === null || memory === null || cpu > .65 || memory < .2) return .5;
  return 1;
}
