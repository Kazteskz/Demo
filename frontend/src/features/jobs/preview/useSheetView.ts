/** Состояние просмотра листа: поиск, фильтры и закрепление столбцов, постепенный показ строк при прокрутке. */
import { useDeferredValue, useMemo, useState, type UIEvent } from 'react';
import type { SheetPreview } from '@/shared/api/types';
import { filterRows, indexSheet, placeRows, type ColumnFilters } from './sheetRows';

const PAGE = 200; // строк за раз: тысячи ячеек сразу браузер рисует с заметной задержкой
const NEAR_END = 600; // пикселей до конца, когда добавляется следующая порция

/** Строки для вывода и управление поиском и фильтрами; смена условий возвращает к первой порции строк. */
export function useSheetView(sheet: SheetPreview) {
  const [search, setSearchValue] = useState('');
  const [filters, setFilters] = useState<ColumnFilters>({});
  const [limit, setLimit] = useState(PAGE);
  const [frozen, setFrozen] = useState(0);
  const query = useDeferredValue(search);

  const index = useMemo(() => indexSheet(sheet), [sheet]);
  const header = useMemo(
    () =>
      placeRows(
        sheet,
        index,
        sheet.rows.filter((r) => r.number <= sheet.header_row),
      ),
    [sheet, index],
  );
  const found = useMemo(
    () => filterRows(sheet, index, query, filters),
    [sheet, index, query, filters],
  );
  const body = useMemo(
    () => placeRows(sheet, index, found.slice(0, limit)),
    [sheet, index, found, limit],
  );

  return {
    index,
    header,
    body,
    query: query.trim(),
    search,
    filters,
    /** Сколько первых столбцов остаётся на месте при прокрутке вбок. */
    frozen,
    setFrozen,
    found: found.length,
    total: sheet.rows.filter((r) => r.number > sheet.header_row).length,
    filtered: query.trim() !== '' || Object.values(filters).some((v) => v.length > 0),
    setSearch: (value: string) => {
      setSearchValue(value);
      setLimit(PAGE);
    },
    setFilter: (col: number, values: string[]) => {
      setFilters((prev) => ({ ...prev, [col]: values }));
      setLimit(PAGE);
    },
    reset: () => {
      setSearchValue('');
      setFilters({});
      setLimit(PAGE);
    },
    onScroll: (event: UIEvent<HTMLElement>) => {
      const { scrollHeight, scrollTop, clientHeight } = event.currentTarget;
      if (scrollHeight - scrollTop - clientHeight < NEAR_END && limit < found.length) {
        setLimit(limit + PAGE);
      }
    },
  };
}

export type SheetViewState = ReturnType<typeof useSheetView>;
