import type { ReactNode } from "react";
import { EmptyState } from "./PageStates";

export type TableColumn<Row> = {
  key: string;
  header: string;
  render: (row: Row) => ReactNode;
};

export function DataTable<Row>({
  rows,
  columns,
  getRowKey,
  label,
  emptyMessage = "No records to show yet.",
}: {
  rows: Row[];
  columns: TableColumn<Row>[];
  getRowKey: (row: Row) => string | number;
  label: string;
  emptyMessage?: string;
}) {
  if (rows.length === 0) {
    return <EmptyState title={emptyMessage} />;
  }

  return (
    <div className="table-scroll">
      <table aria-label={label}>
        <thead>
          <tr>{columns.map((column) => <th key={column.key} scope="col">{column.header}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={getRowKey(row)}>
              {columns.map((column) => <td key={column.key}>{column.render(row)}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
