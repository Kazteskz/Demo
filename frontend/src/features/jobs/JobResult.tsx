/** Итог выполненного задания: скачивание и просмотр готовых файлов и пересчёт с другими параметрами. */
import { Alert, Button, Result } from 'antd';
import type { ReactNode } from 'react';
import type { Job } from '@/shared/api/types';
import { groupIssues } from './groupIssues';
import { IssuesTable } from './IssuesTable';
import { OutputFile } from './OutputFile';

interface Props {
  job: Job;
  params?: ReactNode;
  canRerun?: boolean;
  running?: boolean;
  onRerun?: () => void;
  onReset: () => void;
}

/**
 * Экран «готово» со ссылкой на каждый файл результата и кнопкой новой обработки; под ним — предупреждения
 * запуска (job.run_issues), если они есть. Если у инструмента
 * есть параметры (params), под ним — их поля и «Пересчитать», доступная после изменения значений.
 */
export function JobResult({ job, params, canRerun, running, onRerun, onReset }: Props) {
  return (
    <div className="flex flex-col gap-4">
      <Result
        status="success"
        title="Готово"
        subTitle={
          job.outputs.length === 1
            ? 'Файл результата сформирован.'
            : 'Файлы результата сформированы.'
        }
        extra={
          <div className="flex flex-col items-center gap-3">
            {job.outputs.map((name) => (
              <OutputFile key={name} jobId={job.id} name={name} />
            ))}
            <Button type="link" onClick={onReset}>
              Обработать другие файлы
            </Button>
          </div>
        }
      />
      {job.run_issues.length > 0 && (
        <div className="flex flex-col gap-4">
          <Alert type="warning" showIcon title="Проверьте предупреждения" />
          <IssuesTable groups={groupIssues(job.run_issues)} />
        </div>
      )}
      {params && (
        <div className="flex flex-col gap-2 border-t border-gray-200 pt-6">
          {params}
          <div>
            <Button size="large" disabled={!canRerun} loading={running} onClick={onRerun}>
              Пересчитать
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}
