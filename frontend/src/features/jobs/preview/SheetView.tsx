/** Один лист в просмотре: поиск со счётчиком найденных строк, закрепление столбцов и таблица. */
import { SearchOutlined } from '@ant-design/icons';
import { Button, Empty, Input } from 'antd';
import type { SheetPreview } from '@/shared/api/types';
import { FreezeSelect } from './FreezeSelect';
import { SheetTable } from './SheetTable';
import { useSheetView } from './useSheetView';

/** Поиск и фильтры действуют в пределах листа; у длинного листа — предупреждение, что показан не весь. */
export function SheetView({ sheet }: { sheet: SheetPreview }) {
  const view = useSheetView(sheet);
  if (sheet.rows.length === 0)
    return (
      <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} className="py-16" description="Лист пустой" />
    );
  return (
    <div className="flex h-full flex-col gap-3">
      <div className="flex flex-wrap items-center gap-3">
        <Input
          allowClear
          className="w-80"
          prefix={<SearchOutlined />}
          placeholder="Поиск по листу"
          aria-label="Поиск по листу"
          value={view.search}
          onChange={(e) => view.setSearch(e.target.value)}
        />
        <span className="text-muted">
          {view.filtered ? `Найдено строк: ${view.found} из ${view.total}` : `Строк: ${view.total}`}
        </span>
        {view.filtered && (
          <Button type="link" size="small" onClick={view.reset}>
            Сбросить
          </Button>
        )}
        <FreezeSelect columns={sheet.columns} value={view.frozen} onChange={view.setFrozen} />
        {sheet.truncated && (
          <span className="text-warning">
            Лист большой, показана только его часть. Целиком — в скачанном файле.
          </span>
        )}
      </div>
      <SheetTable sheet={sheet} view={view} />
    </div>
  );
}
