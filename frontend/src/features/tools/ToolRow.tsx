/** Строка карточек на странице раздела: цепочка с шагами и стрелками или инструменты без цепочки. */
import { ArrowRightOutlined } from '@ant-design/icons';
import { Typography } from 'antd';
import type { ToolInfo } from '@/shared/api/types';
import { ToolCard } from './ToolCard';

/** titled — подписать и строку без цепочки (когда рядом есть цепочки со своими заголовками). */
export function ToolRow({ tools, titled }: { tools: ToolInfo[]; titled: boolean }) {
  const chain = tools[0]?.chain;
  const title = chain ?? (titled ? 'Другие инструменты' : undefined);
  return (
    <section>
      {title && (
        <Typography.Title level={5} className="!mb-3">
          {title}
        </Typography.Title>
      )}
      <div className="grid grid-cols-1 gap-x-8 gap-y-4 sm:grid-cols-2 lg:grid-cols-3">
        {tools.map((tool, index) => (
          <div key={tool.id} className="relative">
            {chain && index > 0 && (
              <ArrowRightOutlined className="!absolute top-1/2 -left-8 hidden! w-8 -translate-y-1/2 justify-center !text-gray-400 sm:inline-flex!" />
            )}
            <ToolCard tool={tool} step={chain ? index + 1 : undefined} />
          </div>
        ))}
      </div>
    </section>
  );
}
