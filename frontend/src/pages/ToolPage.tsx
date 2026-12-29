/** Страница одного инструмента; строится по его описанию из GET /api/tools. */
import { useParams } from 'react-router';
import { JobRunner } from '@/features/jobs/JobRunner';
import { useTool } from '@/features/tools/useTools';
import { QueryState } from '@/shared/ui/QueryState';

/** Инструмент из адреса …/tools/:toolId: рабочая область на весь экран; пока его нет — загрузка или сообщение. */
export function ToolPage() {
  const { toolId = '' } = useParams();
  const query = useTool(toolId);
  if (query.data) return <JobRunner key={query.data.id} tool={query.data} />;

  return (
    <div className="p-5">
      <QueryState query={query} empty="Инструмент не найден.">
        {() => null}
      </QueryState>
    </div>
  );
}
