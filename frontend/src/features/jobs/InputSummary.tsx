/** Загруженные файлы задания и выбор листа для тех входов, где он предусмотрен. */
import { Select, Typography } from 'antd';
import type { Job, ToolInfo } from '@/shared/api/types';
import { FileIcon } from './FileIcon';

interface Props {
  tool: ToolInfo;
  job: Job;
  disabled: boolean;
  onSelectSheet: (key: string, sheet: string) => void;
}

/** Строка на каждый вход: имя файла или список файлов (при нескольких входах — с названием входа) и выбор листа,
 * если он нужен. */
export function InputSummary({ tool, job, disabled, onSelectSheet }: Props) {
  return (
    <div className="flex flex-col gap-3 rounded-lg bg-(--ant-color-fill-quaternary) p-4">
      {tool.inputs.map((input) => {
        const item = job.inputs[input.key];
        if (!item) return null;
        return (
          <div key={input.key} className="flex flex-wrap items-center gap-x-6 gap-y-2">
            <span className="flex min-w-0 items-center gap-2">
              <span className="text-lg">
                <FileIcon name={item.filename} />
              </span>
              {tool.inputs.length > 1 && (
                <Typography.Text type="secondary">{input.title}:</Typography.Text>
              )}
              {input.multiple ? (
                <Typography.Text strong>
                  {item.filenames.length === 1
                    ? item.filenames[0]
                    : `${item.filenames.length} файлов: ${item.filenames.join(', ')}`}
                </Typography.Text>
              ) : (
                <Typography.Text strong ellipsis className="max-w-md">
                  {item.filename}
                </Typography.Text>
              )}
            </span>
            {input.sheet_select && item.sheets.length > 0 && (
              <span className="flex items-center gap-2">
                <Typography.Text type="secondary">Лист:</Typography.Text>
                <Select
                  aria-label={`Лист файла «${input.title}»`}
                  className="min-w-72"
                  value={item.sheet ?? undefined}
                  placeholder="Выберите лист"
                  status={item.sheet ? undefined : 'error'}
                  disabled={disabled}
                  options={item.sheets.map((name) => ({ value: name, label: name }))}
                  onChange={(name: string) => onSelectSheet(input.key, name)}
                />
              </span>
            )}
          </div>
        );
      })}
    </div>
  );
}
