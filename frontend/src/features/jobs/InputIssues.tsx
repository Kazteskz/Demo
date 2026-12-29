/** Предупреждения проверки входных файлов на экране результата: их уже показывали перед запуском. */
import { DownOutlined, RightOutlined } from '@ant-design/icons';
import { Button } from 'antd';
import { useState } from 'react';
import type { IssueGroup } from './groupIssues';
import { IssuesTable } from './IssuesTable';

/** Сначала свёрнуты, чтобы не заслонять предупреждения запуска. */
export function InputIssues({ groups }: { groups: IssueGroup[] }) {
  const [open, setOpen] = useState(false);
  return (
    <section className="flex flex-col items-start gap-2">
      <Button
        type="text"
        className="-ml-2 px-2"
        icon={open ? <DownOutlined /> : <RightOutlined />}
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        Предупреждения проверки входных файлов ({groups.length})
      </Button>
      {open && (
        <div className="w-full">
          <IssuesTable groups={groups} />
        </div>
      )}
    </section>
  );
}
