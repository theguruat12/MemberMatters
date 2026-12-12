// The browser build: the package's default entry is the Node stream API,
// which does nothing in a browser bundle.
import { stringify } from 'csv-stringify/browser/esm/sync';

// The subset of a QTable column definition the export needs. `field` reads
// the same way QTable does: a top-level key, or a function of the row.
export interface CsvColumn<Row> {
  label: string;
  field: string | ((row: Row) => unknown);
}

const cellValue = <Row>(row: Row, column: CsvColumn<Row>): unknown =>
  typeof column.field === 'function'
    ? column.field(row)
    : (row as Record<string, unknown>)[column.field];

// Flat rows for the CSV: a header row of column labels, then one row per
// table row with each column's raw field value (not its display `format`).
export function buildCsvRows<Row>(
  rows: Row[],
  columns: CsvColumn<Row>[]
): unknown[][] {
  return [
    columns.map((column) => column.label),
    ...rows.map((row) => columns.map((column) => cellValue(row, column))),
  ];
}

export function tableToCsv<Row>(
  rows: Row[],
  columns: CsvColumn<Row>[]
): string {
  return stringify(buildCsvRows(rows, columns), {
    // Without a BOM, Excel reads the file as ANSI and mangles non-ASCII names.
    bom: true,
    // Members choose their own names, and a spreadsheet would run a cell
    // like `=HYPERLINK(...)` as a formula when an admin opens the export.
    escape_formulas: true,
  });
}
