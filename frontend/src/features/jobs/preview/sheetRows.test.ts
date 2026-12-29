/** Тесты логики просмотра листа: поиск, фильтры и объединения, часть строк которых скрыта. */
import { describe, expect, it } from 'vitest';
import type { SheetPreview } from '@/shared/api/types';
import { columnValues, filterRows, indexSheet, placeRows } from './sheetRows';

/** Лист из строк текста (с номера 1), объединения — [top, left, bottom, right]. */
function makeSheet(rows: string[][], merges: number[][] = []): SheetPreview {
  return {
    name: 'Лист',
    columns: rows[0]!.map((_, i) => ({ index: i + 1, letter: 'ABC'[i]!, width: 64 })),
    rows: rows.map((texts, r) => ({
      number: r + 1,
      height: null,
      cells: texts.map((text, c) => ({ col: c + 1, text, style: 0, pending: false })),
    })),
    merges: merges.map(([top, left, bottom, right]) => ({
      top: top!,
      left: left!,
      bottom: bottom!,
      right: right!,
    })),
    styles: [],
    header_row: 1,
    gridlines: true,
    truncated: false,
    choices: [],
    formulas: [],
  };
}

// Монтажная единица A2:A4 — одной ячейкой на три кабеля
const sheet = makeSheet(
  [
    ['Единица', 'Кабель'],
    ['ОПУ', 'W1'],
    ['', 'W2'],
    ['', 'W10'],
    ['ОРУ', 'W2'],
  ],
  [[2, 1, 4, 1]],
);
const index = indexSheet(sheet);
const numbers = (search: string, filters = {}) =>
  filterRows(sheet, index, search, filters).map((r) => r.number);

describe('просмотр листа', () => {
  it('ищет без учёта регистра, шапку не считает', () => {
    expect(numbers('w1')).toEqual([2, 4]);
    expect(numbers('кабель')).toEqual([]);
  });

  it('значение объединённой ячейки относится ко всем её строкам', () => {
    expect(numbers('', { 1: ['ОПУ'] })).toEqual([2, 3, 4]);
    expect(numbers('', { 1: ['ОПУ'], 2: ['W2'] })).toEqual([3]);
    expect(columnValues(sheet, index, 1)).toEqual(['ОПУ', 'ОРУ']);
    expect(columnValues(sheet, index, 2)).toEqual(['W1', 'W2', 'W10']);
  });

  it('объединение сжимается до показанных строк', () => {
    const all = placeRows(sheet, index, sheet.rows);
    expect(all[1]!.cells[0]).toMatchObject({ rowSpan: 3, cell: { text: 'ОПУ' } });
    expect(all[2]!.cells.map((c) => c.col)).toEqual([2]);
    // Первая строка объединения скрыта: текст показывает следующая
    const part = placeRows(sheet, index, [sheet.rows[2]!, sheet.rows[4]!]);
    expect(part[0]!.cells[0]).toMatchObject({ rowSpan: 1, cell: { text: 'ОПУ' } });
    expect(part[1]!.cells[0]).toMatchObject({ rowSpan: 1, cell: { text: 'ОРУ' } });
  });

  it('объединение по столбцам занимает одну ячейку', () => {
    const wide = makeSheet([['Направление', '', 'Длина']], [[1, 1, 1, 2]]);
    const [row] = placeRows(wide, indexSheet(wide), wide.rows);
    expect(row!.cells.map((c) => [c.col, c.colSpan])).toEqual([
      [1, 2],
      [3, 1],
    ]);
  });
});
