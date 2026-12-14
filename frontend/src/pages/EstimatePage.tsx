/** Раздел «Смета»: инструменты для работы с локальными сметами. */
import { Typography } from 'antd';
import { ToolsList } from '@/features/tools/ToolsList';

/** Заголовок раздела и его инструменты. */
export function EstimatePage() {
  return (
    <div className="flex flex-col gap-6">
      <div>
        <Typography.Title level={2} className="!mb-1">
          Смета
        </Typography.Title>
        <Typography.Text type="secondary">
          Обработка локальных смет: раскладка затрат по статьям.
        </Typography.Text>
      </div>
      <ToolsList section="estimate" />
    </div>
  );
}
