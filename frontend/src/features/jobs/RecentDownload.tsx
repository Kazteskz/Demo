/** Скачивание результата недавнего задания прямо из списка. */
import { DownloadOutlined } from '@ant-design/icons';
import { Button, Dropdown } from 'antd';
import { downloadUrl } from './api';
import type { RecentJob } from './recentStore';

/** Один файл результата скачивается сразу, несколько — выбором из списка. */
export function RecentDownload({ job }: { job: RecentJob }) {
  const [first, ...rest] = job.outputs;
  if (first === undefined) return null;
  if (rest.length === 0) {
    return (
      <Button
        size="small"
        icon={<DownloadOutlined />}
        href={downloadUrl(job.id, first)}
        download={first}
        aria-label={`Скачать «${first}»`}
      >
        Скачать
      </Button>
    );
  }
  return (
    <Dropdown
      trigger={['click']}
      placement="bottomRight"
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
      <Button size="small" icon={<DownloadOutlined />}>
        Скачать ({job.outputs.length})
      </Button>
    </Dropdown>
  );
}
