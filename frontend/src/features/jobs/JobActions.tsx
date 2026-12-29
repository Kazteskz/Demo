/** Основное действие текущего шага под левой панелью: проверить, сформировать или пересчитать, начать заново. */
import { Button, Popconfirm } from 'antd';
import type { ReactNode } from 'react';
import type { JobFlow } from './useJobFlow';

/** Кнопки в строку и пояснение над ними, почему действие пока недоступно. */
function Actions({ hint, children }: { hint?: string | false; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-2">
      {hint && <p className="m-0 text-xs text-muted">{hint}</p>}
      <div className="flex flex-wrap gap-2">{children}</div>
    </div>
  );
}

/**
 * Загрузка: «Проверить» — если проверка не запускается сама или прошлая не удалась. Проверка: запуск доступен
 * без ошибок и с заполненными параметрами. Результат: «Пересчитать» — у инструмента с параметрами, после их
 * изменения; если таблицу правили, спрашивает: правки пересчёт не переносит.
 */
export function JobActions({ flow, hasParams }: { flow: JobFlow; hasParams: boolean }) {
  const { job } = flow;
  if (flow.step === 'upload' || !job) {
    if (!flow.manualCheck && !(flow.error && flow.canCheck)) {
      return flow.checking || flow.loading ? null : (
        <Actions hint="Проверка начнётся сама, когда файлы выбраны.">{null}</Actions>
      );
    }
    return (
      <Actions>
        <Button
          type="primary"
          className="flex-1"
          disabled={!flow.canCheck}
          loading={flow.checking}
          onClick={flow.check}
        >
          Проверить
        </Button>
      </Actions>
    );
  }

  const busy = flow.checking || flow.running;
  if (flow.step === 'check') {
    if (job.status !== 'ready') {
      // Лист не выбран — сначала это, а не другой файл
      const noSheet = Object.values(job.inputs).some((i) => i.sheets.length > 0 && !i.sheet);
      return (
        <Actions>
          <Button
            type={noSheet ? 'default' : 'primary'}
            className="flex-1"
            disabled={busy}
            onClick={flow.reset}
          >
            Загрузить исправленный файл
          </Button>
        </Actions>
      );
    }
    return (
      <Actions hint={!flow.params.complete && 'Заполните обязательные параметры.'}>
        <Button
          type="primary"
          className="flex-1"
          loading={flow.running}
          disabled={!flow.params.complete || flow.checking}
          onClick={flow.start}
        >
          Сформировать результат
        </Button>
        <Button disabled={busy} onClick={flow.reset}>
          Загрузить другой файл
        </Button>
      </Actions>
    );
  }

  const edited = Object.keys(job.edited).length > 0;
  const changed = flow.params.changedSince(job);
  return (
    <Actions hint={hasParams && !changed && 'Чтобы пересчитать, измените параметры.'}>
      {hasParams && (
        <Popconfirm
          disabled={!edited}
          title="Ваши правки пропадут"
          description="Таблица будет построена заново. Правленую копию при необходимости скачайте."
          okText="Пересчитать"
          cancelText="Отмена"
          onConfirm={flow.start}
        >
          <Button
            type={changed ? 'primary' : 'default'}
            className="flex-1"
            disabled={!flow.params.complete || !changed}
            loading={flow.running}
            onClick={edited ? undefined : flow.start}
          >
            Пересчитать
          </Button>
        </Popconfirm>
      )}
      <Button className={hasParams ? '' : 'flex-1'} disabled={busy} onClick={flow.reset}>
        Обработать другие файлы
      </Button>
    </Actions>
  );
}
