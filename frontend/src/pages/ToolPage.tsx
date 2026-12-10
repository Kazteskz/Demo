/** Страница одного инструмента; строится по его описанию из GET /api/tools. */
import { Typography } from 'antd';
import { useParams } from 'react-router';
import { JobRunner } from '@/features/jobs/JobRunner';
import { useTool } from '@/features/tools/useTools';
import { QueryState } from '@/shared/ui/QueryState';

/** Инструмент из адреса /tools/:toolId: заголовок, описание и рабочая область с загрузкой файла. */
export function ToolPage() {
  const { toolId = '' } = useParams();
  const query = useTool(toolId);

  return (
    <QueryState query={query} empty="Инструмент не найден.">
      {(tool) => (
        <div className="flex flex-col gap-6">
          <div>
            <Typography.Title level={2} className="!mb-1">
              {tool.title}
            </Typography.Title>
            <Typography.Text type="secondary">{tool.description}</Typography.Text>
          </div>
          <JobRunner key={tool.id} tool={tool} />
        </div>
      )}
    </QueryState>
  );
}
