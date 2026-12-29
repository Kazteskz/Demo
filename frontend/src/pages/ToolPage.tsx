/** Страница одного инструмента; строится по его описанию из GET /api/tools. */
import { useParams } from 'react-router';
import { JobRunner } from '@/features/jobs/JobRunner';
import { SECTIONS } from '@/features/tools/sections';
import { ToolIcon } from '@/features/tools/ToolIcon';
import { useTool } from '@/features/tools/useTools';
import { PageHeader } from '@/shared/ui/PageHeader';
import { QueryState } from '@/shared/ui/QueryState';

/** Инструмент из адреса …/tools/:toolId: ссылка на раздел, заголовок, описание и рабочая область с загрузкой файла. */
export function ToolPage() {
  const { toolId = '' } = useParams();
  const query = useTool(toolId);

  return (
    <QueryState query={query} empty="Инструмент не найден.">
      {(tool) => (
        <div className="flex flex-col gap-6">
          <PageHeader
            title={tool.title}
            description={tool.description}
            icon={<ToolIcon tool={tool} />}
            back={{ to: SECTIONS[tool.section].path, label: SECTIONS[tool.section].title }}
          />
          <JobRunner key={tool.id} tool={tool} />
        </div>
      )}
    </QueryState>
  );
}
