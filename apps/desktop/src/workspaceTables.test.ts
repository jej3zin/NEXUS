import { describe, expect, it } from "vitest";
import { parseCells, validColumns, validWorkspaceTable, type Column } from "./workspaceTables";

const columns: Column[] = [
  { name: "Nome", type: "text" },
  { name: "Quantidade", type: "number" },
  { name: "Pronto", type: "boolean" },
];

describe("workspace table contracts", () => {
  it("stores typed values and treats empty fields as null", () => {
    expect(parseCells(columns, ["Tarefa", "-2.5", "false"])).toEqual(["Tarefa", -2.5, false]);
    expect(parseCells(columns, ["", "", ""])).toEqual([null, null, null]);
    expect(() => parseCells(columns, ["Tarefa", "Infinity", "true"])).toThrow("Quantidade");
  });

  it("rejects duplicate names and mismatched stored values", () => {
    expect(validColumns([columns[0], { name: " nome ", type: "number" }])).toBe(false);
    const table = { id: "table", name: "Registros", columns, rows: [{ id: "row", cells: ["A", 1, true] }] };
    expect(validWorkspaceTable(table)).toBe(true);
    expect(validWorkspaceTable({ ...table, rows: [{ id: "row", cells: ["A", "1", true] }] })).toBe(false);
  });
});
