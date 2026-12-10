/** Рабочая область инструмента: шаги «Загрузка → Проверка → Результат» поверх useJobFlow. */
import { Alert, Card, Spin, Steps } from 'antd';
import type { ToolInfo } from '@/shared/api/types';
import { CheckReport } from './CheckReport';
import { FileDrop } from './FileDrop';
import { InputSummary } from './InputSummary';
import { JobResult } from './JobResult';
import { useJobFlow, type FlowStep } from './useJobFlow';

const STEP_INDEX: Record<FlowStep, number> = { upload: 0, check: 1, result: 2 };

/** Показывает шаги и содержимое текущего шага; ошибки сервера — над содержимым. */
export function JobRunner({ tool }: { tool: ToolInfo }) {
  const flow = useJobFlow(tool);

  return (
    <Card>
      <Steps
        className="!mb-8"
        current={STEP_INDEX[flow.step]}
        items={[{ title: 'Загрузка файла' }, { title: 'Проверка' }, { title: 'Результат' }]}
      />
      {flow.error && <Alert className="!mb-4" type="error" showIcon title={flow.error.message} />}
      {flow.step === 'upload' && (
        <Spin spinning={flow.checking} tip="Проверяем файл…">
          <div className="grid gap-4 md:grid-cols-2">
            {tool.inputs.map((input) => (
              <FileDrop
                key={input.key}
                input={input}
                file={flow.files[input.key]}
                disabled={flow.checking}
                onSelect={(file) => flow.selectFile(input.key, file)}
              />
            ))}
          </div>
        </Spin>
      )}
      {flow.step === 'check' && flow.job && (
        <Spin spinning={flow.checking} tip="Проверяем лист…">
          <div className="flex flex-col gap-4">
            <InputSummary
              tool={tool}
              job={flow.job}
              disabled={flow.checking || flow.running}
              onSelectSheet={flow.selectSheet}
            />
            <CheckReport
              job={flow.job}
              running={flow.running}
              onRun={flow.start}
              onReset={flow.reset}
            />
          </div>
        </Spin>
      )}
      {flow.step === 'result' && flow.job && <JobResult job={flow.job} onReset={flow.reset} />}
    </Card>
  );
}
