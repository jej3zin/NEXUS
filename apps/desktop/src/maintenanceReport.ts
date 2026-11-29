export type Report = {kind: string; rows: [string, string][]};
const MAX_INPUT = 1024 * 1024;
const HEX = /^[0-9a-f]{64}$/;
const COMMIT = /^(?:[0-9a-f]{40}|[0-9a-f]{64})$/;
function object(value: unknown): Record<string, unknown> {
 if (value === null || typeof value !== "object" || Array.isArray(value)) throw Error("Objeto inválido.");
 return value as Record<string, unknown>;
}
function text(value: unknown, limit = 2000): string {
 if (typeof value !== "string" || !value.trim() || value.length > limit || /[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f\u202a-\u202e\u2066-\u2069]/.test(value)) throw Error("Texto inválido.");
 return value;
}
function digest(value: unknown, pattern = HEX): string {
 const result = text(value, 64);
 if (!pattern.test(result)) throw Error("Identificador inválido.");
 return result;
}
function flag(value: unknown): string {
 if (typeof value !== "boolean") throw Error("Indicador inválido.");
 return value ? "Sim" : "Não";
}
function count(value: unknown): string {
 if (typeof value !== "number" || !Number.isSafeInteger(value) || value < 0) throw Error("Número inválido.");
 return String(value);
}
export function parseMaintenanceReport(raw: string): Report {
 if (raw.length > MAX_INPUT || new TextEncoder().encode(raw).length > MAX_INPUT) throw Error("Relatório excede o limite de 1 MiB em UTF-8.");
 const report = object(JSON.parse(raw));
 if (["payload", "checks", "archives"].filter(key => Object.hasOwn(report, key)).length !== 1) throw Error("Tipo de relatório ambíguo ou desconhecido.");
 if ("payload" in report) {
  const p = object(report.payload);
  const state = text(report.state, 20);
  if (!["pending", "reviewed", "rejected", "cancelled"].includes(state)) throw Error("Estado inválido.");
  const risk = text(p.risk, 10);
  if (!["low", "medium", "high"].includes(risk)) throw Error("Risco inválido.");
  if (!Array.isArray(p.paths) || p.paths.length < 1 || p.paths.length > 20) throw Error("Caminhos inválidos.");
  const paths = p.paths.map(path => text(path, 240));
  if (new Set(paths).size !== paths.length || paths.some(path => !/^[a-zA-Z0-9_-][a-zA-Z0-9_.-]*(?:\/[a-zA-Z0-9_-][a-zA-Z0-9_.-]*)*$/.test(path))) throw Error("Caminhos inválidos.");
  const base = digest(p.base_sha, COMMIT), candidate = digest(p.candidate_sha, COMMIT);
  if (base === candidate || base.length !== candidate.length) throw Error("Commits incompatíveis.");
  return {kind: "Proposta", rows: [["ID", text(report.id, 120)], ["Estado declarado", state], ["Objetivo", text(p.objective, 500)], ["Justificativa", text(p.rationale)], ["Risco declarado", risk], ["Digest", digest(report.digest)], ["Base", base], ["Candidato", candidate], ["Proveniência", text(p.provenance)], ...paths.map((path, i): [string, string] => [`Arquivo ${i + 1}`, text(path, 240)])]};
 }
 if ("checks" in report) {
  const checks = object(report.checks);
  const rows: [string, string][] = [["Proposta", digest(report.proposal_digest)], ["Candidato", digest(report.candidate_sha, COMMIT)]];
  for (const key of ["unit", "regression", "security", "review"]) {
   const check = object(checks[key]);
   rows.push([key + " — digest corresponde (declarado)", flag(check.digest_matches)], [key + " — aprovado (declarado)", flag(check.declared_passed)]);
  }
  return {kind: "Evidências", rows};
 }
 if ("archives" in report) {
  if (!Array.isArray(report.archives) || report.archives.length > 4096) throw Error("Catálogo inválido.");
  const rows: [string, string][] = [["Total em bytes (declarado)", count(report.total_bytes)], ["Entradas ignoradas", count(report.skipped_entries)], ["Quantidade a preservar", count(report.keep_latest)]];
  const seen = new Set<string>();
  let total = 0;
  if (Number(count(report.keep_latest)) < 1 || Number(report.keep_latest) > 4096) throw Error("Retenção inválida.");
  for (const entry of report.archives) {
   const a = object(entry);
   const recommendation = text(a.recommendation, 30);
   if (!["keep", "review_manually"].includes(recommendation)) throw Error("Recomendação inválida.");
   const id = digest(a.archive_id), bytes = Number(count(a.bytes));
   if (seen.has(id) || bytes < 1 || bytes > 16 * 1024 * 1024) throw Error("Backup inválido.");
   seen.add(id); total += bytes;
   rows.push([id, `${count(a.bytes)} bytes — ${recommendation === "keep" ? "Preservar" : "Revisar manualmente"}`]);
  }
  if (total !== report.total_bytes) throw Error("Total do catálogo incompatível.");
  return {kind: "Catálogo de backups", rows};
 }
 throw Error("Tipo de relatório não reconhecido.");
}
