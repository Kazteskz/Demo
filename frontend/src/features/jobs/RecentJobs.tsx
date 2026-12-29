/** Блок «Недавние задания» на главной: последние результаты этого браузера по всем разделам. */
import { Button, Typography } from 'antd';
import { useAllTools } from '@/features/tools/useTools';
import { RecentJobRow } from './RecentJobRow';
import { clearRecentJobs, useRecentJobs } from './recentStore';

/** Пока заданий нет или список инструментов не загружен — ничего; задания удалённых инструментов не показываются. */
export function RecentJobs() {
  const { data: tools = [] } = useAllTools();
  const rows = useRecentJobs().flatMap((job) => {
    const tool = tools.find((item) => item.id === job.toolId);
    return tool ? [{ job, tool }] : [];
  });
  if (rows.length === 0) return null;

  return (
    <section>
      <div className="mb-3 flex items-center justify-between gap-4">
        <Typography.Title level={5} className="!m-0">
          Недавние задания
        </Typography.Title>
        <Button type="text" size="small" onClick={clearRecentJobs}>
          Очистить список
        </Button>
      </div>
      <div className="divide-y divide-(--ant-color-border-secondary) rounded-lg border border-(--ant-color-border-secondary) bg-(--ant-color-bg-container)">
        {rows.map(({ job, tool }) => (
          <RecentJobRow key={job.id} job={job} tool={tool} />
        ))}
      </div>
    </section>
  );
}
