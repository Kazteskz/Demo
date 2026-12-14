/** Карточка инструмента в списке со ссылкой на его страницу. */
import { Card, Typography } from 'antd';
import { Link } from 'react-router';
import type { ToolInfo } from '@/shared/api/types';
import { toolPath } from './useTools';

/** Название и описание инструмента; клик ведёт на его страницу (toolPath). */
export function ToolCard({ tool }: { tool: ToolInfo }) {
  return (
    <Link to={toolPath(tool)} className="block h-full">
      <Card hoverable className="h-full">
        <Typography.Title level={4} className="!mb-2">
          {tool.title}
        </Typography.Title>
        <Typography.Paragraph type="secondary" className="!mb-0">
          {tool.description}
        </Typography.Paragraph>
      </Card>
    </Link>
  );
}
