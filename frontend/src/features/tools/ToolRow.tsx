/** Строка карточек на странице раздела: цепочка с шагами и стрелками или инструменты без цепочки. */
import { ArrowRightOutlined } from '@ant-design/icons';
import type { ToolInfo } from '@/shared/api/types';
import { ToolCard } from './ToolCard';

/** titled — подписать и строку без цепочки (когда рядом есть цепочки со своими заголовками). */
export function ToolRow({ tools, titled }: { tools: ToolInfo[]; titled: boolean }) {
  const chain = tools[0]?.chain;
  const title = chain ?? (titled ? 'Другие инструменты' : undefined);
  return (
    <section>
      {title && <h2 className="mt-0 mb-2 text-sm font-semibold text-muted">{title}</h2>}
      <div className="grid grid-cols-1 gap-x-7 gap-y-3 sm:grid-cols-2 xl:grid-cols-3">
        {tools.map((tool, index) => (
          <div key={tool.id} className="relative">
            {chain && index > 0 && (
              <span
                aria-hidden
                className="absolute top-1/2 -left-7 hidden w-7 -translate-y-1/2 justify-center text-xs text-muted sm:flex"
              >
                <ArrowRightOutlined />
              </span>
            )}
            <ToolCard tool={tool} step={chain ? index + 1 : undefined} />
          </div>
        ))}
      </div>
    </section>
  );
}
