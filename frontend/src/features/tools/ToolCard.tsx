/** Карточка инструмента в списке со ссылкой на его страницу. */
import { Card, Typography } from 'antd';
import { Link } from 'react-router';
import type { ToolInfo } from '@/shared/api/types';
import { toolPath } from './useTools';

/** Классы карточки и заголовка для каждого цвета выделения (ToolInfo.accent). */
const ACCENTS = {
  teal: { card: '!border-teal-500 !bg-teal-50', title: '!text-teal-700' },
  yellow: { card: '!border-yellow-500 !bg-yellow-50', title: '!text-yellow-700' },
} as const;

/** Название и описание инструмента; клик ведёт на его страницу (toolPath). accent — цвет карточки. */
export function ToolCard({ tool }: { tool: ToolInfo }) {
  const accent = tool.accent ? ACCENTS[tool.accent] : undefined;
  return (
    <Link to={toolPath(tool)} className="block h-full">
      <Card hoverable className={`h-full ${accent?.card ?? ''}`}>
        <Typography.Title level={4} className={`!mb-2 ${accent?.title ?? ''}`}>
          {tool.title}
        </Typography.Title>
        <Typography.Paragraph type="secondary" className="!mb-0">
          {tool.description}
        </Typography.Paragraph>
      </Card>
    </Link>
  );
}
