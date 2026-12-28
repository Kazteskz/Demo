/** Раздел «Сигналы»: наименования и перевод сигналов. */
import { Typography } from 'antd';
import { ToolsList } from '@/features/tools/ToolsList';

/** Заголовок раздела и его инструменты. */
export function SignalsPage() {
  return (
    <div className="flex flex-col gap-6">
      <div>
        <Typography.Title level={2} className="!mb-1">
          Сигналы
        </Typography.Title>
        <Typography.Text type="secondary">
          Перевод наименований сигналов и перенос сигналов из старого проекта SICAM SAS в новый
          проект EPLAN.
        </Typography.Text>
      </div>
      <ToolsList section="signals" />
    </div>
  );
}
