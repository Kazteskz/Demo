/** Отчёт проверки: итог (можно ли запускать), таблица проблем и кнопки действий. */
import { Alert, Button, Space } from 'antd';
import type { Job } from '@/shared/api/types';
import { groupIssues } from './groupIssues';
import { IssuesTable } from './IssuesTable';

interface Props {
  job: Job;
  running: boolean;
  onRun: () => void;
  onReset: () => void;
}

/**
 * Ошибки блокируют запуск (нужен исправленный файл); с одними предупреждениями запуск разрешён.
 * Счётчики считают разные проблемы, а не ячейки: повтор одной ошибки в 50 строках — одна ошибка.
 */
export function CheckReport({ job, running, onRun, onReset }: Props) {
  const groups = groupIssues(job.issues);
  const errors = groups.filter((g) => g.severity === 'error').length;
  const warnings = groups.length - errors;
  const canRun = job.status === 'ready';

  return (
    <div className="flex flex-col gap-4">
      {canRun ? (
        <Alert
          type={warnings ? 'warning' : 'success'}
          showIcon
          title={warnings ? `Ошибок нет, предупреждений: ${warnings}` : 'Ошибок не найдено'}
          description={
            warnings ? 'Результат можно сформировать, но проверьте предупреждения.' : undefined
          }
        />
      ) : (
        <Alert
          type="error"
          showIcon
          title={`Найдено ошибок: ${errors}`}
          description="Исправьте их в исходном файле и загрузите его заново."
        />
      )}
      {job.issues.length > 0 && <IssuesTable issues={job.issues} />}
      <Space>
        {canRun && (
          <Button type="primary" size="large" loading={running} onClick={onRun}>
            Сформировать результат
          </Button>
        )}
        <Button size="large" onClick={onReset}>
          {canRun ? 'Загрузить другой файл' : 'Загрузить исправленный файл'}
        </Button>
      </Space>
    </div>
  );
}
