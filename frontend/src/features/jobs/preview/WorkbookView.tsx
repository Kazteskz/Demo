/** Просмотр книги Excel или CSV: загрузка листов с сервера и вкладки. */
import { useQuery } from '@tanstack/react-query';
import { Tabs } from 'antd';
import { useState } from 'react';
import { QueryState } from '@/shared/ui/QueryState';
import { getPreview } from '../api';
import { SheetView } from './SheetView';

/** Листы вкладками; у книги с одним листом вкладок нет. Не кэшируется: пересчёт меняет файл под тем же именем. */
export function WorkbookView({ jobId, filename }: { jobId: string; filename: string }) {
  const [active, setActive] = useState('0');
  const query = useQuery({
    queryKey: ['preview', jobId, filename],
    queryFn: () => getPreview(jobId, filename),
    gcTime: 0,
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
              {sheet && <SheetView key={active} sheet={sheet} />}
            </div>
          </div>
        );
      }}
    </QueryState>
  );
}
