/** Список недавних заданий на главной: последние результаты этого браузера по всем разделам. */
import { Button, Table } from 'antd';
import type { ColumnsType } from 'antd/es/table';
import dayjs from 'dayjs';
import { Link } from 'react-router';
import { SECTIONS, toolPath } from '@/features/tools/sections';
import { useAllTools } from '@/features/tools/useTools';
import type { ToolInfo } from '@/shared/api/types';
import { QueryState } from '@/shared/ui/QueryState';
import { TableFrame } from '@/shared/ui/TableFrame';
import { RecentDownload } from './RecentDownload';
import { clearRecentJobs, useRecentJobs, type RecentJob } from './recentStore';

interface Row {
  job: RecentJob;
  tool: ToolInfo;
}

const columns: ColumnsType<Row> = [
  {
    title: 'Инструмент',
    width: 260,
    render: (_, { job, tool }) => (
      <Link
        to={`${toolPath(tool)}?job=${encodeURIComponent(job.id)}`}
        className="font-medium text-accent-text hover:underline"
      >
        {tool.title}
      </Link>
    ),
  },
  { title: 'Раздел', width: 130, render: (_, { tool }) => SECTIONS[tool.section].label },
  {
    title: 'Входные файлы',
    render: (_, { job }) => (
      <span className="break-words" title={job.files.join('\n')}>
        {job.files[0]}
        {job.files.length > 1 && ` и ещё ${job.files.length - 1}`}
      </span>
    ),
  },
  {
    title: 'Выполнено',
    width: 140,
    align: 'right',
    render: (_, { job }) => (
      <span className="tabular-nums">{dayjs(job.at).format('DD.MM.YYYY HH:mm')}</span>
    ),
  },
  {
    title: 'Результат',
    width: 140,
    align: 'right',
    render: (_, { job }) => <RecentDownload job={job} />,
  },
];

/** Заданий нет — подсказка, где взять инструмент; задания удалённых инструментов не показываются. */
export function RecentJobs() {
  const query = useAllTools();
  const tools = query.data ?? [];
  const rows = useRecentJobs().flatMap((job): Row[] => {
    const tool = tools.find((item) => item.id === job.toolId);
    return tool ? [{ job, tool }] : [];
  });

  return (
    <QueryState
      query={{ ...query, data: query.data && rows }}
      empty="Здесь появятся ваши последние выполненные задания. Выберите инструмент в панели слева."
    >
      {(shown) => (
        <>
          <div className="mb-3 flex items-center justify-between gap-4">
            <p className="m-0 text-muted">
              Последние задания, выполненные в этом браузере. Файлы хранятся на сервере две недели.
            </p>
            <Button type="text" size="small" onClick={clearRecentJobs}>
              Очистить список
            </Button>
          </div>
          <TableFrame>
            <Table<Row>
              size="small"
              rowKey={({ job }) => job.id}
              columns={columns}
              dataSource={shown}
              scroll={{ x: 800 }}
              pagination={false}
            />
          </TableFrame>
        </>
      )}
    </QueryState>
  );
}
