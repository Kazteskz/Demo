/** Состояние сценария инструмента: выбор файлов → проверка → [смена листа] → запуск с параметрами → результат. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { useLocation, useSearchParams } from 'react-router';
import type { Job, ToolInfo } from '@/shared/api/types';
import { createJob, getJob, runJob, selectSheets } from './api';
import { passedFiles } from './nextFile';
import { rememberJob } from './recentStore';
import { useJobParams, type ParamValue } from './useJobParams';

export type FlowStep = 'upload' | 'check' | 'result';

/** Добавляет файлы к уже выбранным; файл с тем же именем заменяется новым. */
function mergeFiles(current: File[], added: File[]): File[] {
  const names = new Set(added.map((f) => f.name));
  return [...current.filter((f) => !names.has(f.name)), ...added];
}

/**
 * Хранит выбранные файлы и параметры запуска. Номер задания — в адресе (?job=…): страницу можно обновить,
 * отправить ссылкой, а «Назад» в браузере возвращает к загрузке. Состояние задания — в кэше запросов; error — ошибка
 * последнего действия. Если у инструмента нет входа с несколькими файлами и необязательного входа,
 * проверка запускается сама, как только выбраны все входы; иначе — кнопкой (manualCheck), чтобы успеть
 * добавить все файлы. Файл, переданный кнопкой «Дальше» (passed), уже выбран, и проверка тоже по кнопке: его
 * можно заменить. Необязательный вход (optional) для проверки не нужен.
 * Выполненное задание попадает в «Недавние» этого браузера (открытое по чужой ссылке — нет).
 * step: upload — ждём файлы или идёт проверка; check — отчёт проверки; result — файл готов.
 */
export function useJobFlow(tool: ToolInfo) {
  const state = useLocation().state as unknown;
  const [passed] = useState(() => passedFiles(state, tool));
  const [files, setFiles] = useState(passed);
  const [search, setSearch] = useSearchParams();
  const client = useQueryClient();
  const jobId = search.get('job');
  const loaded = useQuery({
    queryKey: ['job', jobId],
    queryFn: () => getJob(jobId!),
    enabled: jobId !== null,
    staleTime: Infinity, // меняется только нашими действиями, их ответы кладёт в кэш save
  });
  const foreign = loaded.data !== undefined && loaded.data.tool_id !== tool.id;
  const job = jobId !== null && !foreign ? loaded.data : undefined;
  const params = useJobParams(tool, job);

  /** Запоминает новое состояние задания. */
  function save(next: Job) {
    client.setQueryData(['job', next.id], next);
  }

  const create = useMutation({
    mutationFn: (all: Record<string, File[]>) => createJob(tool.id, all),
    onSuccess: save,
  });
  const sheet = useMutation({
    mutationFn: ({ jobId, key, name }: { jobId: string; key: string; name: string }) =>
      selectSheets(jobId, { [key]: name }),
    onSuccess: save,
  });
  const run = useMutation({
    mutationFn: ({ jobId, values }: { jobId: string; values: Record<string, ParamValue> }) =>
      runJob(jobId, values),
    onSuccess: (next) => {
      save(next);
      if (next.status === 'done') rememberJob(next);
    },
  });

  const step: FlowStep = !job ? 'upload' : job.status === 'done' ? 'result' : 'check';
  const manualCheck =
    tool.inputs.some((input) => input.multiple || input.optional) || Object.keys(passed).length > 0;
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
    create.mutate(all, {
      // Здесь, а не в useMutation: если пользователь уже ушёл со страницы, адрес не меняется
      onSuccess: (next) => {
        params.suggest(next);
        setFiles({});
        setSearch({ job: next.id });
      },
    });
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
    sheet.mutate({ jobId: job.id, key, name }, { onSuccess: params.suggest });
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
    setSearch({});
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
    loading: jobId !== null && loaded.isPending,
    checking: create.isPending || sheet.isPending,
    running: run.isPending,
    error:
      create.error ??
      sheet.error ??
      run.error ??
      (jobId !== null ? loaded.error : null) ??
      (foreign
        ? new Error('Ссылка ведёт на задание другого инструмента. Загрузите файлы заново.')
        : null),
  };
}

/** Состояние и действия сценария инструмента. */
export type JobFlow = ReturnType<typeof useJobFlow>;
