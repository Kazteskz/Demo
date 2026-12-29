/** Один лист в просмотре: строка поиска со счётчиком найденных строк и таблица. */
import { SearchOutlined } from '@ant-design/icons';
import { Button, Empty, Input } from 'antd';
import type { SheetPreview } from '@/shared/api/types';
import { SheetTable } from './SheetTable';
import { useSheetView } from './useSheetView';

/** Поиск и фильтры действуют в пределах листа; у длинного листа — предупреждение, что показан не весь. */
export function SheetView({ sheet }: { sheet: SheetPreview }) {
  const view = useSheetView(sheet);
  if (sheet.rows.length === 0) return <Empty className="py-16" description="Лист пустой" />;
  return (
    <div className="flex h-full flex-col gap-3">
      <div className="flex flex-wrap items-center gap-3">
        <Input
          allowClear
          className="!w-80"
          prefix={<SearchOutlined className="text-gray-400" />}
          placeholder="Поиск по листу"
          aria-label="Поиск по листу"
          value={view.search}
          onChange={(e) => view.setSearch(e.target.value)}
        />
        <span className="text-gray-500 dark:text-slate-400">
          {view.filtered ? `Найдено строк: ${view.found} из ${view.total}` : `Строк: ${view.total}`}
        </span>
        {view.filtered && (
          <Button type="link" size="small" onClick={view.reset}>
            Сбросить
          </Button>
        )}
        {sheet.truncated && (
          <span className="text-amber-600 dark:text-amber-400">
            Лист большой, показана только его часть. Целиком — в скачанном файле.
          </span>
        )}
      </div>
      <SheetTable sheet={sheet} view={view} />
    </div>
  );
}
