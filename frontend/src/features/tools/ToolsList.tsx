/** Карточки инструментов одного раздела, полученных с бэкенда: у каждой цепочки своя строка. */
import type { ToolSection } from '@/shared/api/types';
import { QueryState } from '@/shared/ui/QueryState';
import { ToolRow } from './ToolRow';
import { toolRows } from './toolRows';
import { useTools } from './useTools';

/** Инструменты раздела section с состояниями загрузки, ошибки и «пока пусто». */
export function ToolsList({ section }: { section: ToolSection }) {
  const query = useTools(section);

  return (
    <QueryState query={query} empty="Инструменты пока не подключены">
      {(tools) => (
        <div className="flex flex-col gap-6">
          {toolRows(tools).map((row, _, rows) => (
            <ToolRow key={row[0]?.id} tools={row} titled={rows.length > 1} />
          ))}
        </div>
      )}
    </QueryState>
  );
}
