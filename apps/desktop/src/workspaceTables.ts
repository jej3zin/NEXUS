export const tableLimits = { tables: 10, columns: 6, rows: 30, text: 160, name: 60 };

export const columnTypes = { text: "Texto", number: "Número", boolean: "Sim/não" } as const;
export type ColumnType = keyof typeof columnTypes;
export type Column = { name: string; type: ColumnType };
export type Cell = string | number | boolean | null;
export type Row = { id: string; cells: Cell[] };
export type WorkspaceTable = { id: string; name: string; columns: Column[]; rows: Row[] };

function record(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function name(value: unknown): value is string {
  return typeof value === "string" && value.trim().length > 0 && value.length <= tableLimits.name;
}

function id(value: unknown): value is string {
  return typeof value === "string" && value.length > 0 && value.length <= 64;
}

export function validColumns(columns: unknown): columns is Column[] {
  return Array.isArray(columns) && columns.length > 0 && columns.length <= tableLimits.columns &&
    columns.every(column => record(column) && name(column.name) &&
      typeof column.type === "string" && Object.hasOwn(columnTypes, column.type)) &&
    new Set(columns.map(column => column.name.trim().toLowerCase())).size === columns.length;
}

function validCell(value: unknown, type: ColumnType): value is Cell {
  if (value === null) return true;
  if (type === "text") return typeof value === "string" && value.length <= tableLimits.text;
  if (type === "number") return typeof value === "number" && Number.isFinite(value);
  return typeof value === "boolean";
}

export function validWorkspaceTable(value: unknown): value is WorkspaceTable {
  if (!record(value) || !id(value.id) || !name(value.name) || !validColumns(value.columns) ||
      !Array.isArray(value.rows) || value.rows.length > tableLimits.rows) return false;
  const { columns, rows } = value;
  return rows.every(row => record(row) && id(row.id) && Array.isArray(row.cells) &&
    row.cells.length === columns.length && row.cells.every((cell, index) => validCell(cell, columns[index].type))) &&
    new Set(rows.map(row => row.id)).size === rows.length;
}

export function parseCells(columns: Column[], input: string[]): Cell[] {
  if (columns.length !== input.length) throw new Error("Preencha os campos da tabela.");
  return columns.map((column, index) => {
    const raw = input[index];
    if (!raw.trim()) return null;
    const value = column.type === "number" ? Number(raw) :
      column.type === "boolean" ? raw === "true" ? true : raw === "false" ? false : raw : raw;
    if (!validCell(value, column.type)) throw new Error(`Valor inválido em “${column.name}”.`);
    return value;
  });
}
