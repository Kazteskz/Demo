/** Раздел «Обследование»: подготовка к выезду на ПС, оформление и сверка результатов обследования. */
import { Typography } from 'antd';
import { ToolsList } from '@/features/tools/ToolsList';

/** Заголовок раздела и его инструменты. */
export function SurveyPage() {
  return (
    <div className="flex flex-col gap-6">
      <div>
        <Typography.Title level={2} className="!mb-1">
          Обследование
        </Typography.Title>
        <Typography.Text type="secondary">
          Перед выездом — книга обследования из старого проекта SICAM SAS, после — нарезка на файлы
          заказчика и сверка файлов, заполненных разными людьми.
        </Typography.Text>
      </div>
      <ToolsList section="survey" />
    </div>
  );
}
