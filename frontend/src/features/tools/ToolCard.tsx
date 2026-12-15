/** Карточка инструмента в списке со ссылкой на его страницу. */
import { Card, Typography } from 'antd';
import { Link } from 'react-router';
import type { ToolInfo } from '@/shared/api/types';
import { toolPath } from './useTools';

/** Название и описание инструмента; клик ведёт на его страницу (toolPath). accent «teal» — бирюзовая карточка. */
export function ToolCard({ tool }: { tool: ToolInfo }) {
  const teal = tool.accent === 'teal';
  return (
    <Link to={toolPath(tool)} className="block h-full">
      <Card hoverable className={teal ? 'h-full !border-teal-500 !bg-teal-50' : 'h-full'}>
        <Typography.Title level={4} className={teal ? '!mb-2 !text-teal-700' : '!mb-2'}>
          {tool.title}
        </Typography.Title>
        <Typography.Paragraph type="secondary" className="!mb-0">
          {tool.description}
        </Typography.Paragraph>
      </Card>
    </Link>
  );
}
