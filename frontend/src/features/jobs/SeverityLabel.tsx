/** Тип проблемы значком и словом: красный — ошибка, жёлтый — предупреждение. */
import { CloseCircleFilled, WarningFilled } from '@ant-design/icons';
import type { Issue } from '@/shared/api/types';

/** Слово рядом со значком: тип понятен и без различения цветов. */
export function SeverityLabel({ severity }: { severity: Issue['severity'] }) {
  const isError = severity === 'error';
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
      <span aria-hidden className={isError ? 'text-danger' : 'text-warning'}>
        {isError ? <CloseCircleFilled /> : <WarningFilled />}
      </span>
      {isError ? 'Ошибка' : 'Предупреждение'}
    </span>
  );
}
