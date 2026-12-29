/** Ячейка листа в просмотре: оформление из книги, подсветка найденного текста, пометка формулы, правка. */
import { use, useState, type CSSProperties } from 'react';
import type { CellStyle } from '@/shared/api/types';
import { CellInput } from './CellInput';
import { EditContext } from './editContext';
import type { PlacedCell } from './sheetRows';

const PT = 96 / 72; // пунктов в пикселях

/** Оформление ячейки из файла (лист белый и в тёмной теме, как в Excel): значения произвольные, классами Tailwind их не выразить. */
function cssOf(style: CellStyle | undefined, gridlines: boolean): CSSProperties {
  const line = (solid?: boolean) => (solid ? '#595959' : gridlines ? '#e5e7eb' : 'transparent');
  return {
    backgroundColor: style?.fill ?? '#ffffff',
    color: style?.color ?? undefined,
    fontWeight: style?.bold ? 600 : 400,
    fontStyle: style?.italic ? 'italic' : undefined,
    fontSize: Math.round((style?.size ?? 11) * PT * 0.9),
    textAlign: style?.align,
    verticalAlign: style?.valign,
    whiteSpace: style?.wrap ? 'pre-wrap' : 'pre',
    writingMode: style?.vertical ? 'sideways-lr' : undefined,
    borderRightColor: line(style?.right),
    borderBottomColor: line(style?.bottom),
  };
}

/** Текст с выделенными вхождениями query (без учёта регистра). */
function Highlighted({ text, query }: { text: string; query: string }) {
  const at = query ? text.toLowerCase().indexOf(query.toLowerCase()) : -1;
  if (at < 0) return <>{text}</>;
  const end = at + query.length;
  return (
    <>
      {text.slice(0, at)}
      <mark className="bg-orange-300">{text.slice(at, end)}</mark>
      <Highlighted text={text.slice(end)} query={query} />
    </>
  );
}

interface Props {
  row: number;
  placed: PlacedCell;
  styles: CellStyle[];
  gridlines: boolean;
  query?: string;
  /** Отступ закреплённого столбца, пикселей; не задан — ячейка прокручивается вместе с листом. */
  left?: number;
}

/** Ячейка таблицы; длинный текст без переноса обрезается по столбцу и виден целиком при наведении.
 * В режиме правки (EditContext) двойной щелчок открывает ввод, изменённая ячейка обведена. */
export function SheetCell({ row, placed, styles, gridlines, query, left }: Props) {
  const editing = use(EditContext);
  const [open, setOpen] = useState(false);
  const { col, cell, colSpan, rowSpan } = placed;
  const style = cell && styles[cell.style];
  const old = cell?.text ?? '';
  const changed = editing?.textAt(row, col);
  const text = changed ?? old;
  const editable = editing?.canEdit(row, col) ?? false;
  return (
    <td
      colSpan={colSpan}
      rowSpan={rowSpan}
      title={text || undefined}
      className={`overflow-hidden border-r border-b px-1 py-0.5 leading-tight text-black/88 break-words ${
        editable ? 'cursor-cell' : ''
      } ${changed === undefined ? '' : 'ring-2 ring-accent ring-inset'} ${left === undefined ? '' : 'sticky z-1'}`}
      style={{ ...cssOf(style, gridlines), left }}
      onDoubleClick={editable ? () => setOpen(true) : undefined}
    >
      {editing && editable && open ? (
        <CellInput
          label={`Ячейка ${row}:${col}`}
          text={text}
          choices={editing.choicesAt(row, col)}
          onCommit={(next) => {
            editing.change(row, col, old, next);
            setOpen(false);
          }}
          onCancel={() => setOpen(false)}
        />
      ) : cell?.pending ? (
        <span
          className="text-black/45"
          title="Формула: готового значения в файле нет, Excel посчитает его при открытии"
        >
          ƒ
        </span>
      ) : (
        <Highlighted text={text} query={query ?? ''} />
      )}
    </td>
  );
}
