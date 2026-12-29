/** Отчёт проверки: итог (можно ли запускать) и таблица проблем. */
import { Alert } from 'antd';
import type { Job } from '@/shared/api/types';
import { groupIssues } from './groupIssues';
import { IssuesTable } from './IssuesTable';

/**
 * Ошибки блокируют запуск (нужен исправленный файл); с одними предупреждениями запуск разрешён.
 * Счётчики считают разные проблемы, а не ячейки: повтор одной ошибки в 50 строках — одна ошибка.
 */
export function CheckReport({ job }: { job: Job }) {
  const groups = groupIssues(job.issues);
  const errors = groups.filter((g) => g.severity === 'error').length;
  const warnings = groups.length - errors;

  return (
    <div className="flex flex-col gap-4">
      {job.status === 'ready' ? (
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
      {groups.length > 0 && <IssuesTable groups={groups} />}
    </div>
  );
}
