/** Рабочая область инструмента: шаги «Загрузка → Проверка → Результат» поверх useJobFlow. */
import { Alert, Button, Card, Spin, Steps } from 'antd';
import { useNextTool } from '@/features/tools/useTools';
import type { ToolInfo } from '@/shared/api/types';
import { Agsk3Status } from './Agsk3Status';
import { templateUrl } from './api';
import { CheckReport } from './CheckReport';
import { FileDrop } from './FileDrop';
import { InputSummary } from './InputSummary';
import { JobResult } from './JobResult';
import { ParamsForm } from './ParamsForm';
import { useJobFlow, type FlowStep } from './useJobFlow';

const STEP_INDEX: Record<FlowStep, number> = { upload: 0, check: 1, result: 2 };

/** Показывает шаги и содержимое текущего шага; ошибки сервера — над содержимым. */
export function JobRunner({ tool }: { tool: ToolInfo }) {
  const flow = useJobFlow(tool);
  const { data: nextTool } = useNextTool(tool.id);
  const paramsForm = tool.params.length > 0 && (
    <ParamsForm
      params={tool.params}
      values={flow.params.values}
      disabled={flow.running}
      onChange={flow.params.setValue}
    />
  );

  return (
    <Card>
      <Steps
        className="!mb-8"
        current={STEP_INDEX[flow.step]}
        items={[{ title: 'Загрузка файла' }, { title: 'Проверка' }, { title: 'Результат' }]}
      />
      {flow.error && <Alert className="!mb-4" type="error" showIcon title={flow.error.message} />}
      {flow.step === 'upload' && (
        <Spin
          spinning={flow.checking || flow.loading}
          tip={flow.loading ? 'Загружаем задание…' : 'Проверяем файлы…'}
        >
          <div className="flex flex-col gap-4">
            <div className={tool.inputs.length > 1 ? 'grid gap-4 md:grid-cols-2' : ''}>
              {tool.inputs.map((input) => (
                <div key={input.key} className="flex flex-col gap-3">
                  <FileDrop
                    input={input}
                    files={flow.files[input.key] ?? []}
                    disabled={flow.checking}
                    templateHref={input.template ? templateUrl(tool.id, input.key) : undefined}
                    onSelect={(files) => flow.selectFiles(input.key, files)}
                    onRemove={(name) => flow.removeFile(input.key, name)}
                  />
                  {input.catalogue === 'agsk3' && <Agsk3Status />}
                </div>
              ))}
            </div>
            {flow.manualCheck && (
              <div>
                <Button
                  type="primary"
                  size="large"
                  disabled={!flow.canCheck}
                  loading={flow.checking}
                  onClick={flow.check}
                >
                  Проверить
                </Button>
              </div>
            )}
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
              params={flow.job.status === 'ready' ? paramsForm : null}
              runDisabled={!flow.params.complete}
              running={flow.running}
              onRun={flow.start}
              onReset={flow.reset}
            />
          </div>
        </Spin>
      )}
      {flow.step === 'result' && flow.job && (
        <JobResult
          job={flow.job}
          nextTool={nextTool}
          editable={tool.editable}
          params={paramsForm}
          canRerun={flow.params.complete && flow.params.changedSince(flow.job)}
          running={flow.running}
          onRerun={flow.start}
          onReset={flow.reset}
        />
      )}
    </Card>
  );
}
