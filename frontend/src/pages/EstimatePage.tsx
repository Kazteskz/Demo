/** Раздел «Смета»: пока заглушка, инструменты ещё не подключены. */
import { Empty, Typography } from 'antd';

/** Заголовок раздела и сообщение, что он в разработке. */
export function EstimatePage() {
  return (
    <div className="flex flex-col gap-6">
      <div>
        <Typography.Title level={2} className="!mb-1">
          Смета
        </Typography.Title>
        <Typography.Text type="secondary">Инструменты для составления смет.</Typography.Text>
      </div>
      <Empty description="Раздел в разработке" />
    </div>
  );
}
