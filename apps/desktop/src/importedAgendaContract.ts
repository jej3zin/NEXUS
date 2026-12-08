export type ArchiveItem = Record<string, unknown> & { id: string };
export type ArchivePage = { items: ArchiveItem[]; next: string | null };

function record(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
function identifier(value: unknown): value is string {
  return typeof value === "string" && value.trim().length > 0 && Array.from(value).length <= 200 && !value.includes("\0");
}
export function decodeArchivePage(value: unknown, after = ""): ArchivePage {
  if (!record(value) || !Array.isArray(value.items) || value.items.length > 50 ||
      !(value.next === null || identifier(value.next))) throw new Error("Invalid archive page");
  const ids = new Set<string>();
  const items: ArchiveItem[] = [];
  for (const item of value.items) {
    if (!record(item) || !identifier(item.id) || item.id === after || ids.has(item.id)) throw new Error("Invalid archive identity");
    ids.add(item.id);
    items.push({ ...item, id: item.id });
  }
  if (value.next !== null && (items.length !== 50 || items[49].id !== value.next)) throw new Error("Invalid archive cursor");
  return { items, next: value.next };
}

export function archiveText(value: unknown): string {
  if (typeof value === "string") return value.slice(0, 16384);
  if (typeof value === "number" && Number.isFinite(value)) return String(value);
  return "—";
}
