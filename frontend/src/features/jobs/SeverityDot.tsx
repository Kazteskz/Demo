/** Тип проблемы цветным кругом: красный — ошибка, жёлтый — предупреждение; название — в подсказке. */
import { Tooltip } from 'antd';
import type { Issue } from '@/shared/api/types';

/** Круг с подсказкой; название типа доступно и программам чтения с экрана. */
export function SeverityDot({ severity }: { severity: Issue['severity'] }) {
  const isError = severity === 'error';
  const label = isError ? 'Ошибка' : 'Предупреждение';
  return (
    <Tooltip title={label}>
      <span
        role="img"
        aria-label={label}
        className={`inline-block size-4 rounded-full align-middle ${isError ? 'bg-red-500' : 'bg-amber-400'}`}
      />
    </Tooltip>
  );
}
