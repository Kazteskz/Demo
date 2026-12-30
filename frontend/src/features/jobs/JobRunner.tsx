/** Страница инструмента поверх useJobFlow: слева файлы, параметры и запуск, справа отчёт проверки или результат. */
import { Alert, Spin } from 'antd';
import { SECTIONS } from '@/features/tools/sections';
import { useNextTool } from '@/features/tools/useTools';
import type { ToolInfo } from '@/shared/api/types';
import { PageBar } from '@/shared/ui/PageBar';
import { PanelSection } from '@/shared/ui/PanelSection';
import { Workspace } from '@/shared/ui/Workspace';
import { CheckReport } from './CheckReport';
import { FlowSteps } from './FlowSteps';
import { InputSummary } from './InputSummary';
import { JobActions } from './JobActions';
import { JobInputs } from './JobInputs';
import { JobResult } from './JobResult';
import { ParamsForm } from './ParamsForm';
import { UploadHint } from './UploadHint';
import { useJobFlow, type JobFlow } from './useJobFlow';

/** Что сейчас делает сервер; null — ничего. */
function progress(flow: JobFlow): string | null {
  if (flow.loading) return 'Загружаем задание…';
  if (flow.running) return 'Формируем результат…';
  if (flow.checking) return flow.step === 'upload' ? 'Проверяем файлы…' : 'Проверяем лист…';
  return null;
}

/** Параметры показываются, когда запуск возможен: значения по умолчанию сервер подбирает по файлам. */
export function JobRunner({ tool }: { tool: ToolInfo }) {
  const flow = useJobFlow(tool);
  const { data: nextTool } = useNextTool(tool.id);
  const { job, step } = flow;
  const busy = progress(flow);
  const section = SECTIONS[tool.section];
  const hasParams = tool.params.length > 0;

  return (
    <>
      <PageBar
        title={tool.title}
        parent={{ to: section.path, label: section.title }}
        info={tool.description}
        extra={<FlowSteps step={step} />}
      />
      <Workspace
        side={
          <>
            <PanelSection title="Входные файлы">
              {job ? (
                <InputSummary
                  tool={tool}
                  job={job}
                  disabled={flow.checking || flow.running}
                  onSelectSheet={flow.selectSheet}
                />
              ) : (
                <JobInputs tool={tool} flow={flow} />
              )}
            </PanelSection>
            {hasParams && job && (job.status === 'ready' || job.status === 'done') && (
              <PanelSection title="Параметры">
                <ParamsForm
                  params={tool.params}
                  values={flow.params.values}
                  options={job.options}
                  disabled={flow.running}
                  onChange={flow.params.setValue}
                />
              </PanelSection>
            )}
          </>
        }
        actions={<JobActions flow={flow} hasParams={hasParams} />}
      >
        {flow.error && <Alert className="mb-4" type="error" showIcon title={flow.error.message} />}
        {step === 'upload' ? (
          <UploadHint text={tool.description} busy={busy} />
        ) : (
          <Spin spinning={busy !== null} description={busy}>
            {step === 'check' && job && <CheckReport key={job.id} job={job} />}
            {step === 'result' && job && (
              <JobResult
                job={job}
                nextTool={nextTool}
                editable={tool.editable}
                rebuild={tool.rebuild}
              />
            )}
          </Spin>
        )}
      </Workspace>
    </>
  );
}
