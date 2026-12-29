/** Ход работы в верхней панели: «Файлы → Проверка → Результат». */
import { Steps } from 'antd';
import type { FlowStep } from './useJobFlow';

const STEP_INDEX: Record<FlowStep, number> = { upload: 0, check: 1, result: 2 };

/** На узком экране скрыт: место нужнее названию инструмента. */
export function FlowSteps({ step }: { step: FlowStep }) {
  return (
    <Steps
      size="small"
      className="hidden w-md lg:flex"
      current={STEP_INDEX[step]}
      items={[{ title: 'Файлы' }, { title: 'Проверка' }, { title: 'Результат' }]}
    />
  );
}
