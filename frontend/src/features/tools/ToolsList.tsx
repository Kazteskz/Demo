/** Карточки инструментов одного раздела, полученных с бэкенда: у каждой цепочки своя строка. */
import type { ToolSection } from '@/shared/api/types';
import { QueryState } from '@/shared/ui/QueryState';
import { ToolCard } from './ToolCard';
import { toolRows } from './toolRows';
import { useTools } from './useTools';

/** Инструменты раздела section с состояниями загрузки, ошибки и «пока пусто». */
export function ToolsList({ section }: { section: ToolSection }) {
  const query = useTools(section);

  return (
    <QueryState query={query} empty="Инструменты пока не подключены">
      {(tools) => (
        <div className="flex flex-col gap-4">
          {toolRows(tools).map((row) => (
            <div key={row[0]?.id} className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {row.map((tool) => (
                <ToolCard key={tool.id} tool={tool} />
              ))}
            </div>
          ))}
        </div>
      )}
    </QueryState>
  );
}
