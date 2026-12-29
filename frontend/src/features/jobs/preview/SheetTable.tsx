/** Лист книги таблицей: буквы столбцов с фильтрами, номера строк, шапка закреплена сверху. */
import type { SheetPreview } from '@/shared/api/types';
import { ColumnFilter } from './ColumnFilter';
import { SheetCell } from './SheetCell';
import { columnValues, type PlacedRow } from './sheetRows';
import type { SheetViewState } from './useSheetView';

const ROW_NUMBER_WIDTH = 52;
const PT = 96 / 72;
const MIN_FILTER_WIDTH = 50; // в более узком столбце значок фильтра не помещается рядом с буквой
const STICKY_HEADER_ROWS = 5; // более высокая шапка закрыла бы экран: она прокручивается вместе со строками

const service =
  'border-r border-b border-gray-200 bg-gray-100 text-xs font-normal text-gray-500 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-400';

interface RowsProps {
  rows: PlacedRow[];
  sheet: SheetPreview;
  query?: string;
}

/** Строки листа с номерами Excel слева. */
function Rows({ rows, sheet, query }: RowsProps) {
  return rows.map((row) => (
    <tr key={row.number} style={{ height: row.height ? row.height * PT : 20 }}>
      <th className={`sticky left-0 ${service}`}>{row.number}</th>
      {row.cells.map((placed) => (
        <SheetCell
          key={placed.col}
          row={row.number}
          placed={placed}
          styles={sheet.styles}
          gridlines={sheet.gridlines}
          query={query}
        />
      ))}
    </tr>
  ));
}

/** Таблица листа с собственной прокруткой; следующие строки подгружаются у нижнего края. */
export function SheetTable({ sheet, view }: { sheet: SheetPreview; view: SheetViewState }) {
  const width = sheet.columns.reduce((sum, c) => sum + c.width, ROW_NUMBER_WIDTH);
  const stickyHeader = view.header.length <= STICKY_HEADER_ROWS;
  return (
    <div
      className="min-h-0 flex-1 overflow-auto border border-gray-200 bg-gray-50 dark:border-slate-700 dark:bg-slate-900"
      onScroll={view.onScroll}
    >
      <table className="table-fixed border-separate border-spacing-0" style={{ width }}>
        <colgroup>
          <col style={{ width: ROW_NUMBER_WIDTH }} />
          {sheet.columns.map((c) => (
            <col key={c.index} style={{ width: c.width }} />
          ))}
        </colgroup>
        <thead className="sticky top-0 z-10">
          <tr>
            <th className={`sticky left-0 ${service}`} />
            {sheet.columns.map((c) => (
              <th key={c.index} className={service}>
                <span className="flex items-center justify-center overflow-hidden">
                  {c.letter}
                  {c.width >= MIN_FILTER_WIDTH && (
                    <ColumnFilter
                      letter={c.letter}
                      options={() => columnValues(sheet, view.index, c.index)}
                      selected={view.filters[c.index] ?? []}
                      onChange={(values) => view.setFilter(c.index, values)}
                    />
                  )}
                </span>
              </th>
            ))}
          </tr>
          {stickyHeader && <Rows rows={view.header} sheet={sheet} />}
        </thead>
        <tbody>
          {!stickyHeader && <Rows rows={view.header} sheet={sheet} />}
          <Rows rows={view.body} sheet={sheet} query={view.query} />
        </tbody>
      </table>
    </div>
  );
}
