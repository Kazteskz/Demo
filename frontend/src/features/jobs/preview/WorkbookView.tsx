/** Просмотр и правка книги Excel (CSV — только просмотр): загрузка листов с сервера и вкладки. */
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { Tabs } from 'antd';
import { useState } from 'react';
import { QueryState } from '@/shared/ui/QueryState';
import { getPreview } from '../api';
import { EditContext, sheetEditing } from './editContext';
import { SheetView } from './SheetView';
import type { TableEdits } from './useTableEdits';

interface Props {
  jobId: string;
  filename: string;
  table: TableEdits;
}

/** Листы вкладками; у книги с одним листом вкладок нет. Пересчёт меняет файл под тем же именем, поэтому при
 * каждом открытии он загружается заново. После сохранения правок файл — копия, но лист, поиск и прокрутка остаются. */
export function WorkbookView({ jobId, filename, table }: Props) {
  const [active, setActive] = useState('0');
  const query = useQuery({
    queryKey: ['preview', jobId, filename],
    queryFn: () => getPreview(jobId, filename),
    gcTime: 0,
    placeholderData: keepPreviousData,
  });
  return (
    <QueryState query={query} empty="В книге нет листов">
      {({ sheets }) => {
        const sheet = sheets[Number(active)];
        return (
          <div className="flex h-full flex-col">
            {sheets.length > 1 && (
              <Tabs
                size="small"
                activeKey={active}
                onChange={setActive}
                items={sheets.map((s, i) => ({ key: String(i), label: s.name }))}
              />
            )}
            <div className="min-h-0 flex-1">
              {sheet && (
                <EditContext
                  value={table.editing ? sheetEditing(sheet, table.edits, table.change) : null}
                >
                  <SheetView key={active} sheet={sheet} />
                </EditContext>
              )}
            </div>
          </div>
        );
      }}
    </QueryState>
  );
}
