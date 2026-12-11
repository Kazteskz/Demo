/** Состояние сценария инструмента: выбор файлов → проверка → [смена листа] → запуск → результат. */
import { useMutation } from '@tanstack/react-query';
import { useState } from 'react';
import type { Job, ToolInfo } from '@/shared/api/types';
import { createJob, runJob, selectSheets } from './api';

export type FlowStep = 'upload' | 'check' | 'result';

/**
 * Хранит выбранные файлы и последнее состояние задания с сервера; error — ошибка последнего действия.
 * Проверка запускается сама, как только выбраны все входы; смена листа — перепроверка.
 * step: upload — ждём файлы или идёт проверка; check — отчёт проверки; result — файл готов.
 */
export function useJobFlow(tool: ToolInfo) {
  const [files, setFiles] = useState<Record<string, File>>({});
  const [job, setJob] = useState<Job | undefined>();
  const create = useMutation({
    mutationFn: (all: Record<string, File>) => createJob(tool.id, all),
    onSuccess: setJob,
  });
  const sheet = useMutation({
    mutationFn: ({ jobId, key, name }: { jobId: string; key: string; name: string }) =>
      selectSheets(jobId, { [key]: name }),
    onSuccess: setJob,
  });
  const run = useMutation({ mutationFn: runJob, onSuccess: setJob });

  const step: FlowStep = !job ? 'upload' : job.status === 'done' ? 'result' : 'check';

  /** Забывает ошибки прошлых действий: на экране только ошибка последнего. */
  function clearErrors() {
    create.reset();
    sheet.reset();
    run.reset();
  }

  /** Запоминает файл входа key; когда выбраны все входы — отправляет на проверку. */
  function selectFile(key: string, file: File) {
    const next = { ...files, [key]: file };
    setFiles(next);
    if (tool.inputs.every((input) => next[input.key])) {
      clearErrors();
      create.mutate(next);
    }
  }

  /** Выбирает лист входа key и перепроверяет файл. */
  function selectSheet(key: string, name: string) {
    if (!job) return;
    clearErrors();
    sheet.mutate({ jobId: job.id, key, name });
  }

  /** Запускает обработку проверенного задания. */
  function start() {
    if (!job) return;
    clearErrors();
    run.mutate(job.id);
  }

  /** Сбрасывает всё к началу, чтобы загрузить другой или исправленный файл. */
  function reset() {
    setFiles({});
    setJob(undefined);
    clearErrors();
  }

  return {
    files,
    job,
    step,
    selectFile,
    selectSheet,
    reset,
    start,
    checking: create.isPending || sheet.isPending,
    running: run.isPending,
    error: create.error ?? sheet.error ?? run.error,
  };
}
