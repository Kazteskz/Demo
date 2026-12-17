/** Значения параметров запуска инструмента (поля перед расчётом) и проверка, что все заполнены. */
import { useState } from 'react';
import type { Job, ToolInfo } from '@/shared/api/types';

export type ParamValue = number | string;
export type ParamValues = Record<string, ParamValue | null>;

/** Пустое ли значение поля: не введено или одни пробелы. */
export function isEmpty(value: ParamValue | null | undefined): boolean {
  return value === null || value === undefined || (typeof value === 'string' && !value.trim());
}

/** Значения по умолчанию из описания инструмента; null — поле пока пустое. */
function defaults(tool: ToolInfo): ParamValues {
  return Object.fromEntries(tool.params.map((p) => [p.key, p.default ?? null]));
}

/**
 * values — текущие значения полей; complete — все обязательные поля заполнены (можно запускать);
 * changedSince(job) — значения отличаются от тех, с которыми задание уже посчитано.
 */
export function useJobParams(tool: ToolInfo) {
  const [values, setValues] = useState<ParamValues>(() => defaults(tool));

  /** Меняет значение одного параметра; null — поле очищено. */
  function setValue(key: string, value: ParamValue | null) {
    setValues((prev) => ({ ...prev, [key]: value }));
  }

  /** Подставляет значения, подобранные сервером по файлам задания (например, название документа по листу). */
  function suggest(job: Job) {
    setValues((prev) => ({ ...prev, ...job.defaults }));
  }

  const complete = tool.params.every((p) => !p.required || !isEmpty(values[p.key]));

  /** Значения для запроса запуска: очищенный текст уходит пустой строкой, чтобы сервер не подставил умолчание. */
  function filled(): Record<string, ParamValue> {
    return Object.fromEntries(
      Object.entries(values).filter((entry): entry is [string, ParamValue] => entry[1] !== null),
    );
  }

  /** Отличаются ли значения от параметров последнего расчёта задания. */
  function changedSince(job: Job): boolean {
    return tool.params.some((p) => values[p.key] !== job.params[p.key]);
  }

  return { values, setValue, suggest, complete, filled, changedSince };
}
