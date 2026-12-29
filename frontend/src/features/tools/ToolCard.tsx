/** Карточка инструмента в списке со ссылкой на его страницу. */
import { Link } from 'react-router';
import type { ToolInfo } from '@/shared/api/types';
import { toolPath } from './sections';
import { ToolIcon } from './ToolIcon';

/** Значок, название и одна строка о том, что делает инструмент; step — номер шага, если он в цепочке. */
export function ToolCard({ tool, step }: { tool: ToolInfo; step?: number }) {
  return (
    <Link
      to={toolPath(tool)}
      className="flex h-full gap-3 rounded-lg border border-line bg-surface p-3.5 text-ink transition-colors hover:border-accent hover:text-ink"
    >
      <ToolIcon tool={tool} />
      <span className="min-w-0 flex-1">
        <span className="flex items-baseline justify-between gap-2">
          <span className="text-base font-semibold">{tool.title}</span>
          {step !== undefined && <span className="shrink-0 text-xs text-muted">Шаг {step}</span>}
        </span>
        <span className="mt-0.5 block text-muted">{tool.summary}</span>
      </span>
    </Link>
  );
}
