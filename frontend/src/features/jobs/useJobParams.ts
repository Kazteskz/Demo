/** Значения параметров запуска инструмента (поля перед расчётом) и проверка, что все заполнены. */
import { useState } from 'react';
import type { Job, ToolInfo } from '@/shared/api/types';

export type ParamValues = Record<string, number | null>;

/** Значения по умолчанию из описания инструмента; null — поле обязательное и пока пустое. */
function defaults(tool: ToolInfo): ParamValues {
  return Object.fromEntries(tool.params.map((p) => [p.key, p.default ?? null]));
}

/**
 * values — текущие значения полей; complete — все поля заполнены (можно запускать);
 * changedSince(job) — значения отличаются от тех, с которыми задание уже посчитано.
 */
export function useJobParams(tool: ToolInfo) {
  const [values, setValues] = useState<ParamValues>(() => defaults(tool));

  /** Меняет значение одного параметра; null — поле очищено. */
  function setValue(key: string, value: number | null) {
    setValues((prev) => ({ ...prev, [key]: value }));
  }

  const complete = tool.params.every((p) => values[p.key] !== null && values[p.key] !== undefined);

  /** Заполненные значения для запроса запуска. */
  function filled(): Record<string, number> {
    return Object.fromEntries(
      Object.entries(values).filter((entry): entry is [string, number] => entry[1] !== null),
    );
  }

  /** Отличаются ли значения от параметров последнего расчёта задания. */
  function changedSince(job: Job): boolean {
    return tool.params.some((p) => values[p.key] !== job.params[p.key]);
  }

  return { values, setValue, complete, filled, changedSince };
}
