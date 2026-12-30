/** Итог выполненного задания: скачивание и просмотр готовых файлов, следующий шаг и предупреждения. */
import { CheckCircleFilled } from '@ant-design/icons';
import type { Job, ToolInfo } from '@/shared/api/types';
import { groupIssues } from './groupIssues';
import { InputIssues } from './InputIssues';
import { IssuesTable } from './IssuesTable';
import { NextStep } from './NextStep';
import { OutputFile } from './OutputFile';
import { RebuildNotice } from './RebuildNotice';

interface Props {
  job: Job;
  /** Следующий инструмент цепочки, если он есть. */
  nextTool?: ToolInfo;
  /** Таблицы результата можно править в приложении (ToolInfo.editable). */
  editable?: boolean;
  /** Кнопка пересборки файлов по правленой таблице (ToolInfo.rebuild). */
  rebuild?: string | null;
}

/** Файлы результата и справка о них (job.notes), под ними — переход к следующему инструменту цепочки (nextTool), предупреждения запуска
 * (job.run_issues) и свёрнутые предупреждения проверки входных файлов (job.issues), если они есть. */
export function JobResult({ job, nextTool, editable, rebuild }: Props) {
  return (
    <div className="flex flex-col gap-6">
      <section className="flex flex-col gap-2">
        <h2 className="m-0 flex items-center gap-2 text-base font-semibold">
          <span aria-hidden className="text-success">
            <CheckCircleFilled />
          </span>
          Готово
        </h2>
        {job.notes.map((note) => (
          <p key={note} className="m-0 text-muted">
            {note}
          </p>
        ))}
        {rebuild && job.stale && <RebuildNotice job={job} label={rebuild} />}
        <div className="divide-y divide-line rounded-lg border border-line bg-surface">
          {job.outputs.map((name) => (
            <OutputFile
              key={name}
              jobId={job.id}
              name={name}
              primary={job.outputs.length === 1}
              // У результата с правленой копией правят только её
              editable={editable && !job.edited[name] && name.toLowerCase().endsWith('.xlsx')}
            />
          ))}
          {nextTool && <NextStep job={job} tool={nextTool} />}
        </div>
      </section>
      {job.run_issues.length > 0 && (
        <section className="flex flex-col gap-2">
          <h2 className="m-0 text-base font-semibold">Проверьте предупреждения</h2>
          <IssuesTable groups={groupIssues(job.run_issues)} />
        </section>
      )}
      {job.issues.length > 0 && <InputIssues groups={groupIssues(job.issues)} />}
    </div>
  );
}
