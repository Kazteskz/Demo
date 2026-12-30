/** Значения параметров запуска инструмента (поля перед расчётом) и проверка, что все заполнены. */
import { useState } from 'react';
import type { Job, ToolInfo } from '@/shared/api/types';

export type ParamValue = number | string;
export type ParamValues = Record<string, ParamValue | null>;

/** Пустое ли значение поля: не введено или одни пробелы. */
export function isEmpty(value: ParamValue | null | undefined): boolean {
  return value === null || value === undefined || (typeof value === 'string' && !value.trim());
}

/** Значение, каким его запомнит сервер: текст — без пробелов по краям. */
const stored = (value: ParamValue | null | undefined) =>
  typeof value === 'string' ? value.trim() : value;

/** Значения по умолчанию из описания инструмента; null — поле пока пустое. */
function defaults(tool: ToolInfo): ParamValues {
  return Object.fromEntries(tool.params.map((p) => [p.key, p.default ?? null]));
}

/**
 * values — текущие значения полей: введённое пользователем, иначе параметры посчитанного задания job, иначе
 * подобранное по его файлам, иначе умолчания; complete — все обязательные поля заполнены (можно запускать);
 * changedSince(job) — значения отличаются от тех, с которыми задание уже посчитано.
 */
export function useJobParams(tool: ToolInfo, job: Job | undefined) {
  const [edits, setEdits] = useState<ParamValues>({});
  const values: ParamValues = {
    ...defaults(tool),
    ...job?.defaults,
    ...(job?.status === 'done' ? job.params : undefined),
    ...edits,
  };

  /** Меняет значение одного параметра; null — поле очищено. */
  function setValue(key: string, value: ParamValue | null) {
    setEdits((prev) => ({ ...prev, [key]: value }));
  }

  /** Задание проверено заново: подобранное сервером по файлам (например, название документа по листу)
   * важнее введённого раньше. */
  function suggest(checked: Job) {
    setEdits((prev) =>
      Object.fromEntries(Object.entries(prev).filter(([key]) => !(key in checked.defaults))),
    );
  }

  const complete = tool.params.every((p) => !p.required || !isEmpty(values[p.key]));

  /** Значения для запроса запуска: очищенный текст уходит пустой строкой, чтобы сервер не подставил умолчание. */
  function filled(): Record<string, ParamValue> {
    return Object.fromEntries(
      Object.entries(values).filter((entry): entry is [string, ParamValue] => entry[1] !== null),
    );
  }

  /** Отличаются ли значения от параметров последнего расчёта задания. */
  function changedSince(done: Job): boolean {
    return tool.params.some((p) => stored(values[p.key]) !== stored(done.params[p.key]));
  }

  return { values, setValue, suggest, complete, filled, changedSince };
}
