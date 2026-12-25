import {uploadLimit} from "./knowledgePaged";
export const knowledgeMaxBytes = 8 * 1024 * 1024;
export const knowledgeAccept = ".txt,.json,.jsonl,.csv,.xml,.sqlite,.sqlite3,.db";
export type KnowledgeKind = "txt" | "json" | "jsonl" | "csv" | "xml" | "sqlite";
export function knowledgeKind(name: string): KnowledgeKind | undefined {
  const suffix = name.includes(".") ? name.split(".").pop()?.toLowerCase() : undefined;
  switch (suffix) {
    case "txt": case "json": case "jsonl": case "csv": case "xml": return suffix;
    case "sqlite": case "sqlite3": case "db": return "sqlite";
  }
}
export function validateKnowledgeFile(file: Pick<File,"name"|"size">, paged=false): KnowledgeKind {
  const kind = knowledgeKind(file.name);
  if (!kind) throw new Error("Formato de conhecimento não suportado.");
  if (!Number.isSafeInteger(file.size) || file.size < 1 || file.size > uploadLimit(kind,paged))
    throw new Error(paged?"Selecione um arquivo de até 64 MiB, não vazio.":"Selecione um arquivo de até 8 MiB, não vazio.");
  return kind;
}
export const validDigest = (value: unknown): value is string => typeof value === "string" && /^[0-9a-f]{64}$/.test(value);
export function importSource(kind: KnowledgeKind, digest: string): string {
  if (!validDigest(digest) || !["txt","json","jsonl","csv","xml","sqlite"].includes(kind)) throw new Error("Identidade de importação inválida.");
  return "knowledge-import:v1:" + kind + ":" + digest;
}
export type ImportRecord = {content:string;digest:string;ordinal?:number;id?:string};
export type ImportPreview = {digest:string;file_digest:string;count:number;records:ImportRecord[]};
export type ReviewPreview = {source:string;digest:string;count:number;records:ImportRecord[]};
export function validatePreview(value: unknown, source?: string): ImportPreview | ReviewPreview {
  if (!value || typeof value !== "object") throw new Error("Prévia inválida.");
  const p = value as Record<string,unknown>;
  if (!validDigest(p.digest) || !Array.isArray(p.records) || p.records.length > 100 || p.count !== p.records.length ||
      (source === undefined ? !validDigest(p.file_digest) : p.source !== source)) throw new Error("Prévia inválida.");
  for (const record of p.records) {
    if (!record || typeof record.content !== "string" || !record.content.trim() || record.content.length > 24000 || !validDigest(record.digest) ||
        (source !== undefined ? typeof record.id !== "string" || !/^[0-9a-f-]{36}$/.test(record.id) : !Number.isInteger(record.ordinal))) throw new Error("Registro inválido.");
  }
  return p as unknown as ImportPreview | ReviewPreview;
}
