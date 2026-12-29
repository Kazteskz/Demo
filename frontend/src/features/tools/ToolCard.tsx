/** Карточка инструмента в списке со ссылкой на его страницу. */
import { Card, Typography } from 'antd';
import { Link } from 'react-router';
import type { ToolInfo } from '@/shared/api/types';
import { toolPath } from './sections';
import { ToolIcon } from './ToolIcon';

/** Значок, название и одна строка о том, что делает инструмент; step — номер шага, если он в цепочке. */
export function ToolCard({ tool, step }: { tool: ToolInfo; step?: number }) {
  return (
    <Link to={toolPath(tool)} className="block h-full">
      <Card hoverable className="h-full">
        <div className="flex gap-4">
          <ToolIcon tool={tool} />
          <div className="min-w-0">
            {step !== undefined && (
              <Typography.Text type="secondary" className="block text-xs">
                Шаг {step}
              </Typography.Text>
            )}
            <Typography.Title level={5} className="!mt-0 !mb-1">
              {tool.title}
            </Typography.Title>
            <Typography.Text type="secondary">{tool.summary}</Typography.Text>
          </div>
        </div>
      </Card>
    </Link>
  );
}
