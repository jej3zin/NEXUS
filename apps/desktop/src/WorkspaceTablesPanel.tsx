import { useState } from "react";
import { useWorkspaceCollection } from "./workspaceCollection";
import {
  columnTypes, parseCells, tableLimits, validColumns, validWorkspaceTable,
  type Cell, type Column, type ColumnType, type Row, type WorkspaceTable,
} from "./workspaceTables";

const newColumn = (): Column => ({ name: "", type: "text" });

function displayCell(value: Cell) {
  if (value === null) return "—";
  if (typeof value === "boolean") return value ? "Sim" : "Não";
  return String(value);
}

export function WorkspaceTablesPanel() {
  const { items, save, refresh, conflict, error, saving, loading, migrationCount, migrate } = useWorkspaceCollection("tables", tableLimits.tables, validWorkspaceTable);
  const [tableId, setTableId] = useState("");
  const [tableName, setTableName] = useState("");
  const [columns, setColumns] = useState<Column[]>([newColumn()]);
  const [rowId, setRowId] = useState("");
  const [input, setInput] = useState<string[]>([]);
  const [status, setStatus] = useState("");
  const table = items.find(item => item.id === tableId);

  function selectTable(next: WorkspaceTable) {
    setTableId(next.id);
    setRowId("");
    setInput(next.columns.map(() => ""));
    setStatus("");
  }

  async function createTable() {
    setStatus("");
    const name = tableName.trim();
    const nextColumns = columns.map(column => ({ ...column, name: column.name.trim() }));
    if (!name || !validColumns(nextColumns)) {
      setStatus("Informe o nome da tabela e nomes únicos para as colunas.");
      return;
    }
    const next = { id: crypto.randomUUID(), name, columns: nextColumns, rows: [] };
    if (await save([...items, next])) {
      selectTable(next);
      setTableName("");
      setColumns([newColumn()]);
      setStatus("Tabela criada.");
    }
  }

  async function saveRow() {
    if (!table) return;
    setStatus("");
    try {
      const row = { id: rowId || crypto.randomUUID(), cells: parseCells(table.columns, input) };
      const rows = rowId ? table.rows.map(item => item.id === rowId ? row : item) : [...table.rows, row];
      if (await save(items.map(item => item.id === table.id ? { ...item, rows } : item))) {
        selectTable(table);
        setStatus("Registro salvo.");
      }
    } catch (failure) {
      setStatus(failure instanceof Error ? failure.message : "Não foi possível salvar o registro.");
    }
  }

  function editRow(row: Row) {
    setRowId(row.id);
    setInput(row.cells.map(cell => cell === null ? "" : String(cell)));
    setStatus("");
  }

  function changeColumn(index: number, change: Partial<Column>) {
    setColumns(previous => previous.map((column, position) => position === index ? { ...column, ...change } : column));
  }

  return <section aria-busy={saving}>
    <h2>Tabelas do workspace</h2>
    {loading && <p>Carregando tabelas do banco local…</p>}
    {migrationCount > 0 && <div>
      <p>Existem {migrationCount} tabelas antigas. Importe antes de salvar novas tabelas. A cópia original será mantida.</p>
      <button disabled={saving || loading || conflict} onClick={() => void migrate()}>Importar tabelas antigas para SQLite</button>
    </div>}
    {error && !conflict && <button disabled={loading || saving} onClick={() => void refresh()}>Tentar carregar tabelas novamente</button>}
    <details>
      <summary>Nova tabela</summary>
      <form inert={saving} onSubmit={event => { event.preventDefault(); void createTable(); }}>
        <label>Nome da tabela <input required maxLength={tableLimits.name} value={tableName}
          onChange={event => setTableName(event.target.value)}/></label>
        {columns.map((column, index) => <div key={index}>
          <label>Nome da coluna {index + 1} <input required maxLength={tableLimits.name}
            value={column.name} onChange={event => changeColumn(index, { name: event.target.value })}/></label>
          <label>Tipo da coluna {index + 1} <select aria-label={`Tipo da coluna ${index + 1}`}
            value={column.type} onChange={event => changeColumn(index, { type: event.target.value as ColumnType })}>
            {Object.entries(columnTypes).map(([type, label]) => <option key={type} value={type}>{label}</option>)}
          </select></label>
          <button type="button" disabled={columns.length <= 1}
            onClick={() => setColumns(previous => previous.filter((_, position) => position !== index))}>
            Remover coluna {index + 1}
          </button>
        </div>)}
        <button type="button" disabled={columns.length >= tableLimits.columns}
          onClick={() => setColumns(previous => [...previous, newColumn()])}>Adicionar coluna</button>
        <button disabled={loading || saving || conflict || migrationCount > 0 || items.length >= tableLimits.tables}>Criar tabela</button>
      </form>
    </details>
    {items.length > 0 && <label>Tabela <select aria-label="Tabela do workspace" disabled={saving} value={tableId}
      onChange={event => {
        const next = items.find(item => item.id === event.target.value);
        if (next) selectTable(next);
      }}>
      <option value="" disabled>Selecione uma tabela</option>
      {items.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
    </select></label>}
    {table && <>
      <div className="workspace-table-scroll" tabIndex={0} aria-label={`Registros de ${table.name}`}>
        <table>
          <caption>{table.name}</caption>
          <thead><tr>{table.columns.map(column => <th key={column.name} scope="col">{column.name}</th>)}
            <th scope="col">Ações</th></tr></thead>
          <tbody>{table.rows.map((row, index) => <tr key={row.id}>
            {row.cells.map((cell, column) => <td key={column}>{displayCell(cell)}</td>)}
            <td><button disabled={saving} onClick={() => editRow(row)}>Editar registro {index + 1}</button></td>
          </tr>)}</tbody>
        </table>
      </div>
      <form onSubmit={event => { event.preventDefault(); void saveRow(); }}>
        <fieldset disabled={saving || loading || conflict}>
          <legend>{rowId ? "Editar registro" : "Novo registro"}</legend>
          {table.columns.map((column, index) => {
            const change = (value: string) => setInput(previous =>
              previous.map((cell, position) => position === index ? value : cell));
            return <label key={column.name}>{column.name}
              {column.type === "boolean" ? <select aria-label={column.name}
                value={input[index] ?? ""} onChange={event => change(event.target.value)}>
                <option value="">Em branco</option><option value="true">Sim</option><option value="false">Não</option>
              </select> : <input type={column.type === "number" ? "number" : "text"} step="any"
                maxLength={tableLimits.text} value={input[index] ?? ""} onChange={event => change(event.target.value)}/>}
            </label>;
          })}
          <button disabled={!rowId && table.rows.length >= tableLimits.rows}>Salvar registro</button>
          {rowId && <button type="button" onClick={() => selectTable(table)}>Cancelar edição</button>}
        </fieldset>
      </form>
    </>}
    {status && <p role="status">{status}</p>}
    {conflict && <button type="button" disabled={saving || loading} onClick={async () => {
      const current = await refresh();
      if (!current) return;
      const updated = current.find(item => item.id === tableId);
      if (updated) selectTable(updated);
      else {
        setTableId("");
        setRowId("");
        setInput([]);
      }
    }}>Carregar tabelas atuais e descartar edição do registro</button>}
    {error && <p role="alert">{error}</p>}
  </section>;
}
