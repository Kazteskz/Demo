/** Загруженные файлы задания и выбор листа для тех входов, где он предусмотрен. */
import { Select } from 'antd';
import type { Job, ToolInfo } from '@/shared/api/types';
import { FileRow } from './FileRow';

interface Props {
  tool: ToolInfo;
  job: Job;
  disabled: boolean;
  onSelectSheet: (key: string, sheet: string) => void;
}

/** Файлы каждого входа (при нескольких входах — с его названием). Лист меняется до запуска, у выполненного
 * задания он показан текстом: смена листа сбросила бы результат. */
export function InputSummary({ tool, job, disabled, onSelectSheet }: Props) {
  return tool.inputs.map((input) => {
    const item = job.inputs[input.key];
    if (!item) return null;
    const names = item.filenames.length ? item.filenames : [item.filename];
    return (
      <div key={input.key} className="flex flex-col gap-1">
        {tool.inputs.length > 1 && <span className="text-xs text-muted">{input.title}</span>}
        {names.map((name) => (
          <FileRow key={name} name={name} />
        ))}
        {input.sheet_select && item.sheets.length > 0 && (
          <div className="flex items-center gap-2">
            <span className="shrink-0 text-muted">Лист:</span>
            {job.status === 'done' ? (
              item.sheet
            ) : (
              <Select
                aria-label={`Лист файла «${input.title}»`}
                className="min-w-0 flex-1"
                value={item.sheet ?? undefined}
                placeholder="Выберите лист"
                status={item.sheet ? undefined : 'error'}
                disabled={disabled}
                options={item.sheets.map((name) => ({ value: name, label: name }))}
                onChange={(name: string) => onSelectSheet(input.key, name)}
              />
            )}
          </div>
        )}
      </div>
    );
  });
}
