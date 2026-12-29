/** Правка листа в просмотре: что можно менять, списки значений и ещё не сохранённые правки. */
import { createContext } from 'react';
import type { CellEdit, SheetPreview } from '@/shared/api/types';

/** Несохранённые правки книги по адресу ячейки (editKey). */
export type Edits = Record<string, CellEdit>;

/** Правка одного листа; доступна ячейкам через EditContext. */
export interface SheetEditing {
  /** Новый текст ячейки или undefined, если её не меняли. */
  textAt: (row: number, col: number) => string | undefined;
  /** Можно ли менять: не шапка, не формула и не объединённая ячейка. */
  canEdit: (row: number, col: number) => boolean;
  /** Значения выпадающего списка ячейки, если он есть. */
  choicesAt: (row: number, col: number) => string[] | undefined;
  /** Запоминает правку; old — текст из файла. */
  change: (row: number, col: number, old: string, text: string) => void;
}

/** null — обычный просмотр без правки. */
export const EditContext = createContext<SheetEditing | null>(null);

/** Адрес ячейки в книге. */
export const editKey = (sheet: string, row: number, col: number) => `${row}:${col}:${sheet}`;

/** Правки вместе с новой; вернули текст из файла — правки ячейки больше нет. */
export function withEdit(edits: Edits, edit: CellEdit): Edits {
  const next = { ...edits, [editKey(edit.sheet, edit.row, edit.col)]: edit };
  return Object.fromEntries(Object.entries(next).filter(([, { old, text }]) => text !== old));
}

/** Правка листа sheet поверх общих правок книги. */
export function sheetEditing(
  sheet: SheetPreview,
  edits: Edits,
  onEdit: (edit: CellEdit) => void,
): SheetEditing {
  const formulas = new Set(sheet.formulas.map(({ row, col }) => `${row}:${col}`));
  const inside = (area: SheetPreview['merges'][number], row: number, col: number) =>
    area.top <= row && row <= area.bottom && area.left <= col && col <= area.right;
  return {
    textAt: (row, col) => edits[editKey(sheet.name, row, col)]?.text,
    canEdit: (row, col) =>
      row > sheet.header_row &&
      !formulas.has(`${row}:${col}`) &&
      !sheet.merges.some((area) => inside(area, row, col)),
    choicesAt: (row, col) => sheet.choices.find((area) => inside(area, row, col))?.values,
    change: (row, col, old, text) => onEdit({ sheet: sheet.name, row, col, old, text }),
  };
}
