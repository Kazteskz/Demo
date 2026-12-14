/** Главная страница, раздел «КЖ»: список инструментов для кабельных журналов. */
import { Typography } from 'antd';
import { ToolsList } from '@/features/tools/ToolsList';

/** Заголовок, пояснение и инструменты раздела «КЖ». */
export function ToolsPage() {
  return (
    <div className="flex flex-col gap-6">
      <div>
        <Typography.Title level={2} className="!mb-1">
          Инструменты
        </Typography.Title>
        <Typography.Text type="secondary">
          Обработка кабельных журналов, словарей шкафов и спецификаций.
        </Typography.Text>
      </div>
      <ToolsList section="kj" />
    </div>
  );
}
