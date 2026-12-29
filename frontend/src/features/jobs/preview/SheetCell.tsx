/** Ячейка листа в просмотре: оформление из книги, подсветка найденного текста, пометка формулы. */
import type { CSSProperties } from 'react';
import type { CellStyle } from '@/shared/api/types';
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
  placed: PlacedCell;
  styles: CellStyle[];
  gridlines: boolean;
  query?: string;
}

/** Ячейка таблицы; длинный текст без переноса обрезается по столбцу и виден целиком при наведении. */
export function SheetCell({ placed: { cell, colSpan, rowSpan }, styles, gridlines, query }: Props) {
  const style = cell && styles[cell.style];
  return (
    <td
      colSpan={colSpan}
      rowSpan={rowSpan}
      title={cell?.text || undefined}
      className="overflow-hidden border-r border-b px-1 py-0.5 leading-tight text-black/88 break-words"
      style={cssOf(style, gridlines)}
    >
      {cell?.pending ? (
        <span
          className="text-gray-400"
          title="Формула: готового значения в файле нет, Excel посчитает его при открытии"
        >
          ƒ
        </span>
      ) : (
        cell && <Highlighted text={cell.text} query={query ?? ''} />
      )}
    </td>
  );
}
