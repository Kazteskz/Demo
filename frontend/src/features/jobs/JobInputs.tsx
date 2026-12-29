/** Поля загрузки всех входов инструмента: файл, шаблон и состояние справочника АГСК-3 там, где он нужен. */
import type { ToolInfo } from '@/shared/api/types';
import { Agsk3Status } from './Agsk3Status';
import { templateUrl } from './api';
import { FileDrop } from './FileDrop';
import type { JobFlow } from './useJobFlow';

/** Пока файлы проверяются, поля недоступны. */
export function JobInputs({ tool, flow }: { tool: ToolInfo; flow: JobFlow }) {
  return (
    <div className="flex flex-col gap-5">
      {tool.inputs.map((input) => (
        <div key={input.key} className="flex flex-col gap-2">
          <FileDrop
            input={input}
            files={flow.files[input.key] ?? []}
            disabled={flow.checking || flow.loading}
            templateHref={input.template ? templateUrl(tool.id, input.key) : undefined}
            onSelect={(files) => flow.selectFiles(input.key, files)}
            onRemove={(name) => flow.removeFile(input.key, name)}
          />
          {input.catalogue === 'agsk3' && <Agsk3Status />}
        </div>
      ))}
    </div>
  );
}
