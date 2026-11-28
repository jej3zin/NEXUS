export function isHealthy(value: unknown): boolean {
 if (!value || typeof value !== "object") return false;
 const v = value as Record<string, unknown>;
 return v.status === "ok" && v.database === "ok" && v.version === "0.1.0";
}
