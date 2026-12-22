/** Чистая логика листа для просмотра: поиск, фильтр по столбцам и раскладка объединённых ячеек. */
import type { PreviewCell, SheetPreview } from '@/shared/api/types';

export type SheetRow = SheetPreview['rows'][number];
type Merge = SheetPreview['merges'][number];

/** Фильтры столбцов: номер столбца → выбранные значения; пустой список — фильтра нет. */
export type ColumnFilters = Record<number, string[]>;

/** Ячейка для вывода: столбец, содержимое (нет — пустая) и на сколько столбцов и строк растянута. */
export interface PlacedCell {
  col: number;
  cell?: PreviewCell;
  colSpan: number;
  rowSpan: number;
}

/** Строка таблицы: номер в Excel, высота и ячейки (закрытые объединением пропущены). */
export interface PlacedRow {
  number: number;
  height: number | null;
  cells: PlacedCell[];
}

/** Быстрый доступ к листу: ячейка и объединение по адресу. */
export interface SheetIndex {
  cellAt: (row: number, col: number) => PreviewCell | undefined;
  mergeAt: (row: number, col: number) => Merge | undefined;
}

/** Строит SheetIndex; ячейка внутри объединения — это его левая верхняя ячейка. */
export function indexSheet(sheet: SheetPreview): SheetIndex {
  const cells = new Map<string, PreviewCell>();
  for (const row of sheet.rows) {
    for (const cell of row.cells) cells.set(`${row.number}:${cell.col}`, cell);
  }
  // Объединение на целый столбец Excel покрывает миллион строк: обходим только строки листа
  const byRow = new Map<number, Merge[]>();
  for (const { number } of sheet.rows) {
    const found = sheet.merges.filter((m) => m.top <= number && number <= m.bottom);
    if (found.length) byRow.set(number, found);
  }
  const mergeAt = (row: number, col: number) =>
    byRow.get(row)?.find((m) => m.left <= col && col <= m.right);
  return {
    mergeAt,
    cellAt: (row, col) => {
      const merge = mergeAt(row, col);
      return cells.get(merge ? `${merge.top}:${merge.left}` : `${row}:${col}`);
    },
  };
}

/** Строки данных (без шапки), где есть искомый текст и подходят все фильтры столбцов. Регистр не важен. */
export function filterRows(
  sheet: SheetPreview,
  index: SheetIndex,
  search: string,
  filters: ColumnFilters,
): SheetRow[] {
  const query = search.trim().toLowerCase();
  const active = Object.entries(filters)
    .filter(([, values]) => values.length > 0)
    .map(([col, values]) => [Number(col), new Set(values)] as const);
  return sheet.rows.filter((row) => {
    if (row.number <= sheet.header_row) return false;
    const text = (col: number) => index.cellAt(row.number, col)?.text ?? '';
    return (
      active.every(([col, values]) => values.has(text(col))) &&
      (!query || sheet.columns.some((c) => text(c.index).toLowerCase().includes(query)))
    );
  });
}

/** Разные значения столбца под шапкой по алфавиту (числа — по величине); пустое — первым. */
export function columnValues(sheet: SheetPreview, index: SheetIndex, col: number): string[] {
  const values = new Set<string>();
  for (const { number } of sheet.rows) {
    if (number > sheet.header_row) values.add(index.cellAt(number, col)?.text ?? '');
  }
  return [...values].sort((a, b) => a.localeCompare(b, 'ru', { numeric: true }));
}

/**
 * Раскладывает строки по сетке таблицы. Объединение растягивается только на показанные строки и столбцы
 * и начинается с первой из них, поэтому не ломается, когда часть строк скрыта фильтром.
 */
export function placeRows(sheet: SheetPreview, index: SheetIndex, rows: SheetRow[]): PlacedRow[] {
  const cols = sheet.columns.map((c) => c.index);
  return rows.map((row, r) => {
    const cells: PlacedCell[] = [];
    cols.forEach((col, c) => {
      const cell = index.cellAt(row.number, col);
      const merge = index.mergeAt(row.number, col);
      if (!merge) {
        cells.push({ col, cell, colSpan: 1, rowSpan: 1 });
        return;
      }
      const previousRow = rows[r - 1];
      const previousCol = cols[c - 1];
      const covered =
        (previousRow !== undefined && previousRow.number >= merge.top) ||
        (previousCol !== undefined && previousCol >= merge.left);
      if (covered) return;
      let rowSpan = 1;
      while ((rows[r + rowSpan]?.number ?? Infinity) <= merge.bottom) rowSpan += 1;
      let colSpan = 1;
      while ((cols[c + colSpan] ?? Infinity) <= merge.right) colSpan += 1;
      cells.push({ col, cell, colSpan, rowSpan });
    });
    return { number: row.number, height: row.height ?? null, cells };
  });
}
