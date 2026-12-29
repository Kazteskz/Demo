/** Итог выполненного задания: скачивание и просмотр готовых файлов и пересчёт с другими параметрами. */
import { CheckCircleFilled } from '@ant-design/icons';
import { Alert, Button, Popconfirm, Typography } from 'antd';
import type { ReactNode } from 'react';
import type { Job, ToolInfo } from '@/shared/api/types';
import { groupIssues } from './groupIssues';
import { IssuesTable } from './IssuesTable';
import { NextStep } from './NextStep';
import { OutputFile } from './OutputFile';

interface Props {
  job: Job;
  /** Следующий инструмент цепочки, если он есть. */
  nextTool?: ToolInfo;
  /** Таблицы результата можно править в приложении (ToolInfo.editable). */
  editable?: boolean;
  params?: ReactNode;
  canRerun?: boolean;
  running?: boolean;
  onRerun?: () => void;
  onReset: () => void;
}

/**
 * Экран «готово»: кнопка новой обработки и список файлов результата; под ним — переход к следующему
 * инструменту цепочки (nextTool) и предупреждения
 * запуска (job.run_issues), если они есть. Если у инструмента
 * есть параметры (params), под ним — их поля и «Пересчитать», доступная после изменения значений;
 * если таблицу правили, пересчёт спрашивает: правки он не переносит.
 */
export function JobResult({
  job,
  nextTool,
  editable,
  params,
  canRerun,
  running,
  onRerun,
  onReset,
}: Props) {
  const edited = Object.keys(job.edited).length > 0;
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <span className="flex items-center gap-3">
          <CheckCircleFilled className="text-2xl !text-green-600 dark:!text-green-500" />
          <Typography.Title level={4} className="!m-0">
            Готово
          </Typography.Title>
        </span>
        <Button onClick={onReset}>Обработать другие файлы</Button>
      </div>
      <div className="divide-y divide-(--ant-color-border-secondary) rounded-lg border border-(--ant-color-border-secondary)">
        {job.outputs.map((name) => (
          <OutputFile
            key={name}
            jobId={job.id}
            name={name}
            // У результата с правленой копией правят только её
            editable={editable && !job.edited[name] && name.toLowerCase().endsWith('.xlsx')}
          />
        ))}
      </div>
      {nextTool && <NextStep job={job} tool={nextTool} />}
      {job.run_issues.length > 0 && (
        <div className="flex flex-col gap-4">
          <Alert type="warning" showIcon title="Проверьте предупреждения" />
          <IssuesTable groups={groupIssues(job.run_issues)} />
        </div>
      )}
      {params && (
        <div className="flex flex-col gap-2 border-t border-gray-200 pt-6 dark:border-slate-700">
          {params}
          <div>
            <Popconfirm
              disabled={!edited}
              title="Ваши правки пропадут"
              description="Таблица будет построена заново. Правленую копию при необходимости скачайте."
              okText="Пересчитать"
              cancelText="Отмена"
              onConfirm={onRerun}
            >
              <Button
                size="large"
                disabled={!canRerun}
                loading={running}
                onClick={edited ? undefined : onRerun}
              >
                Пересчитать
              </Button>
            </Popconfirm>
          </div>
        </div>
      )}
    </div>
  );
}
