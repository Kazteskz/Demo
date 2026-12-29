/** Строка недавнего задания: инструмент со ссылкой на результат, файл, время и скачивание. */
import { DownloadOutlined } from '@ant-design/icons';
import { Button, Dropdown, Typography } from 'antd';
import dayjs from 'dayjs';
import { Link } from 'react-router';
import { toolPath } from '@/features/tools/sections';
import { ToolIcon } from '@/features/tools/ToolIcon';
import type { ToolInfo } from '@/shared/api/types';
import { downloadUrl } from './api';
import type { RecentJob } from './recentStore';

/** Один файл результата скачивается сразу, несколько — выбором из списка. */
export function RecentJobRow({ job, tool }: { job: RecentJob; tool: ToolInfo }) {
  const [first, ...rest] = job.outputs;
  const more = job.files.length - 1;
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
      <ToolIcon tool={tool} />
      <div className="min-w-48 flex-1">
        <Link
          to={`${toolPath(tool)}?job=${encodeURIComponent(job.id)}`}
          className="font-medium text-blue-600 hover:underline dark:text-blue-400"
        >
          {tool.title}
        </Link>
        <Typography.Text
          type="secondary"
          className="block break-words"
          title={job.files.join('\n')}
        >
          {job.files[0]}
          {more > 0 && ` и ещё ${more}`}
        </Typography.Text>
      </div>
      <Typography.Text type="secondary">{dayjs(job.at).format('DD.MM.YYYY HH:mm')}</Typography.Text>
      {first !== undefined && rest.length === 0 && (
        <Button
          icon={<DownloadOutlined />}
          href={downloadUrl(job.id, first)}
          download={first}
          aria-label={`Скачать «${first}»`}
        >
          Скачать
        </Button>
      )}
      {rest.length > 0 && (
        <Dropdown
          trigger={['click']}
          menu={{
            items: job.outputs.map((name) => ({
              key: name,
              label: (
                <a href={downloadUrl(job.id, name)} download={name}>
                  {name}
                </a>
              ),
            })),
          }}
        >
          <Button icon={<DownloadOutlined />}>Скачать ({job.outputs.length})</Button>
        </Dropdown>
      )}
    </div>
  );
}
