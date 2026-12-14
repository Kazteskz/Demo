/** Сетка карточек инструментов одного раздела, полученных с бэкенда. */
import type { ToolSection } from '@/shared/api/types';
import { QueryState } from '@/shared/ui/QueryState';
import { ToolCard } from './ToolCard';
import { useTools } from './useTools';

/** Инструменты раздела section с состояниями загрузки, ошибки и «пока пусто». */
export function ToolsList({ section }: { section: ToolSection }) {
  const query = useTools(section);

  return (
    <QueryState query={query} empty="Инструменты пока не подключены">
      {(tools) => (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {tools.map((tool) => (
            <ToolCard key={tool.id} tool={tool} />
          ))}
        </div>
      )}
    </QueryState>
  );
}
