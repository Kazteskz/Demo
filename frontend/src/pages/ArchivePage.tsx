/** Раздел «Архив»: прежние инструменты КЖ, убранные из основного раздела. */
import { Typography } from 'antd';
import { ToolsList } from '@/features/tools/ToolsList';

/** Заголовок раздела и его инструменты. */
export function ArchivePage() {
  return (
    <div className="flex flex-col gap-6">
      <div>
        <Typography.Title level={2} className="!mb-1">
          Архив
        </Typography.Title>
        <Typography.Text type="secondary">
          Прежние инструменты раздела «КЖ». Они работают как раньше.
        </Typography.Text>
      </div>
      <ToolsList section="archive" />
    </div>
  );
}
