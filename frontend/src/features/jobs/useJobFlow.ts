/** Состояние сценария инструмента: выбор файлов → проверка → [смена листа] → запуск с параметрами → результат. */
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import type { Job, ToolInfo } from '@/shared/api/types';
import { createJob, runJob, selectSheets } from './api';
import { useJobParams, type ParamValue } from './useJobParams';

export type FlowStep = 'upload' | 'check' | 'result';

/** Добавляет файлы к уже выбранным; файл с тем же именем заменяется новым. */
function mergeFiles(current: File[], added: File[]): File[] {
  const names = new Set(added.map((f) => f.name));
  return [...current.filter((f) => !names.has(f.name)), ...added];
}

/**
 * Хранит выбранные файлы, параметры запуска и последнее состояние задания с сервера; error — ошибка
 * последнего действия. Если у инструмента нет входа с несколькими файлами и необязательного входа,
 * проверка запускается сама, как только выбраны все входы; иначе — кнопкой (manualCheck), чтобы успеть
 * добавить все файлы. Необязательный вход (optional) для проверки не нужен.
 * step: upload — ждём файлы или идёт проверка; check — отчёт проверки; result — файл готов.
 */
export function useJobFlow(tool: ToolInfo) {
  const [files, setFiles] = useState<Record<string, File[]>>({});
  const [job, setJob] = useState<Job | undefined>();
  const params = useJobParams(tool);
  /** Задание проверено: показать его и заполнить форму подобранными по файлам значениями. */
  function checked(next: Job) {
    setJob(next);
    params.suggest(next);
  }

  const create = useMutation({
    mutationFn: (all: Record<string, File[]>) => createJob(tool.id, all),
    onSuccess: checked,
  });
  const sheet = useMutation({
    mutationFn: ({ jobId, key, name }: { jobId: string; key: string; name: string }) =>
      selectSheets(jobId, { [key]: name }),
    onSuccess: checked,
  });
  const run = useMutation({
    mutationFn: ({ jobId, values }: { jobId: string; values: Record<string, ParamValue> }) =>
      runJob(jobId, values),
    onSuccess: setJob,
  });

  const step: FlowStep = !job ? 'upload' : job.status === 'done' ? 'result' : 'check';
  const manualCheck = tool.inputs.some((input) => input.multiple || input.optional);
  const allSelected = (all: Record<string, File[]>) =>
    tool.inputs.every((input) => input.optional || (all[input.key]?.length ?? 0) > 0);

  /** Забывает ошибки прошлых действий: на экране только ошибка последнего. */
  function clearErrors() {
    create.reset();
    sheet.reset();
    run.reset();
  }

  /** Отправляет выбранные файлы на проверку. */
  function check(all: Record<string, File[]> = files) {
    if (!allSelected(all)) return;
    clearErrors();
    create.mutate(all);
  }

  /** Выбор файлов входа key: обычный вход — замена файла, вход с несколькими файлами — добавление. */
  function selectFiles(key: string, selected: File[]) {
    const multiple = tool.inputs.find((input) => input.key === key)?.multiple ?? false;
    const next = { ...files, [key]: multiple ? mergeFiles(files[key] ?? [], selected) : selected };
    setFiles(next);
    if (!manualCheck) check(next);
  }

  /** Убирает файл name из входа key (до проверки). */
  function removeFile(key: string, name: string) {
    setFiles({ ...files, [key]: (files[key] ?? []).filter((f) => f.name !== name) });
  }

  /** Выбирает лист входа key и перепроверяет файл. */
  function selectSheet(key: string, name: string) {
    if (!job) return;
    clearErrors();
    sheet.mutate({ jobId: job.id, key, name });
  }

  /** Запускает обработку проверенного задания (или пересчёт готового) с текущими параметрами. */
  function start() {
    if (!job || !params.complete) return;
    clearErrors();
    run.mutate({ jobId: job.id, values: params.filled() });
  }

  /** Сбрасывает файлы и задание к началу, чтобы загрузить другие или исправленные файлы. */
  function reset() {
    setFiles({});
    setJob(undefined);
    clearErrors();
  }

  return {
    files,
    job,
    step,
    params,
    manualCheck,
    canCheck: allSelected(files),
    check: () => check(),
    selectFiles,
    removeFile,
    selectSheet,
    reset,
    start,
    checking: create.isPending || sheet.isPending,
    running: run.isPending,
    error: create.error ?? sheet.error ?? run.error,
  };
}
