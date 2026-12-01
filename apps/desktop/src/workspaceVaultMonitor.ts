export const vaultStatuses = {
  unchanged: "Sincronizado",
  local_changed: "Alteração local",
  external_changed: "Alteração externa",
  conflict: "Conflito de edição",
  missing: "Arquivo ausente",
  invalid: "Arquivo inválido ou inseguro",
  orphan: "Nota local não encontrada",
} as const;
export type VaultStatus = keyof typeof vaultStatuses;
export type VaultScanEntry = {
  id: string; base_digest: string; filename: string; title: string;
  archived: boolean; status: VaultStatus;
};
export type VaultScanPage = { entries: VaultScanEntry[]; next_cursor: string | null };
const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;
const digest = /^[0-9a-f]{64}$/;
export const entryKey = (entry: VaultScanEntry) => entry.id + ":" + entry.base_digest;
function validEntry(value: unknown): value is VaultScanEntry {
  if (!value || typeof value !== "object") return false;
  const entry = value as Partial<VaultScanEntry>;
  return typeof entry.id === "string" && uuid.test(entry.id) &&
    typeof entry.base_digest === "string" && digest.test(entry.base_digest) &&
    entry.filename === "workspace-" + entry.id + "-" + entry.base_digest + ".md" &&
    typeof entry.title === "string" && entry.title.length <= 200 &&
    typeof entry.archived === "boolean" && typeof entry.status === "string" &&
    Object.prototype.hasOwnProperty.call(vaultStatuses, entry.status);
}
export function parseVaultScanPage(value: unknown, previousCursor: string): VaultScanPage {
  if (!value || typeof value !== "object" || !("entries" in value) || !("next_cursor" in value) ||
      !Array.isArray(value.entries) || value.entries.length > 50 || !value.entries.every(validEntry)) {
    throw new Error("Invalid vault scan page");
  }
  const entries: VaultScanEntry[] = value.entries;
  let last = previousCursor;
  for (const entry of entries) {
    const key = entryKey(entry);
    if (key <= last) throw new Error("Invalid vault scan order");
    last = key;
  }
  if (value.next_cursor !== null && (entries.length !== 50 || value.next_cursor !== last)) {
    throw new Error("Invalid vault scan cursor");
  }
  return { entries, next_cursor: value.next_cursor as string | null };
}
