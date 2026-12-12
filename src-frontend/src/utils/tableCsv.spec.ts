import { describe, it, expect } from 'vitest';
import { buildCsvRows, tableToCsv, CsvColumn } from './tableCsv';

interface Row {
  name: { full: string };
  email: string;
  state: string;
  rfid?: string | null;
}

// Shaped like the member list's QTable columns: a function field for the
// nested name, plain keys for the rest.
const columns: CsvColumn<Row>[] = [
  { label: 'Name', field: (row) => row.name.full },
  { label: 'Email', field: 'email' },
  { label: 'Status', field: 'state' },
];

const row = (full: string, extra: Partial<Row> = {}): Row => ({
  name: { full },
  email: `${full.split(' ')[0].toLowerCase()}@example.org`,
  state: 'active',
  ...extra,
});

const BOM = '﻿';
const lines = (csv: string) => csv.replace(BOM, '').trimEnd().split('\n');

describe('buildCsvRows', () => {
  it('starts with a header row of column labels', () => {
    expect(buildCsvRows([], columns)).toEqual([['Name', 'Email', 'Status']]);
  });

  it('flattens each row in order, reading function and key fields', () => {
    const rows = [row('Ada Lovelace'), row('Alan Turing', { state: 'noob' })];

    expect(buildCsvRows(rows, columns)).toEqual([
      ['Name', 'Email', 'Status'],
      ['Ada Lovelace', 'ada@example.org', 'active'],
      ['Alan Turing', 'alan@example.org', 'noob'],
    ]);
  });
});

describe('tableToCsv', () => {
  it('writes a header and one line per row', () => {
    const csv = tableToCsv([row('Ada Lovelace')], columns);

    expect(lines(csv)).toEqual([
      'Name,Email,Status',
      'Ada Lovelace,ada@example.org,active',
    ]);
  });

  it('starts with a UTF-8 BOM so Excel keeps non-ASCII names intact', () => {
    const csv = tableToCsv([row('Åsa Öberg')], columns);

    expect(csv.startsWith(BOM)).toBe(true);
    expect(lines(csv)[1]).toBe('Åsa Öberg,åsa@example.org,active');
  });

  it('quotes values containing commas, quotes and newlines', () => {
    const csv = tableToCsv([row('Smith, "Jo"\nJr')], columns);

    expect(csv).toContain('"Smith, ""Jo""\nJr"');
  });

  it('leaves missing values as empty cells', () => {
    const withRfid: CsvColumn<Row>[] = [
      ...columns,
      { label: 'RFID', field: 'rfid' },
    ];
    const csv = tableToCsv(
      [row('Ada Lovelace', { rfid: null }), row('Alan Turing')],
      withRfid
    );

    expect(lines(csv).slice(1)).toEqual([
      'Ada Lovelace,ada@example.org,active,',
      'Alan Turing,alan@example.org,active,',
    ]);
  });

  it.each(['=', '+', '-', '@'])(
    'stops a value starting with %s running as a spreadsheet formula',
    (prefix) => {
      const name = `${prefix}SUM(A1)`;
      const csv = tableToCsv([row(name, { email: 'x@example.org' })], columns);

      expect(lines(csv)[1]).toBe(`'${name},x@example.org,active`);
    }
  );
});
