/** Недавние выполненные задания: список хранится в браузере, у каждого пользователя свой. */
import { useMemo, useSyncExternalStore } from 'react';
import type { Job } from '@/shared/api/types';

/** Запись списка: чего хватает для строки и ссылок, само задание — на сервере. */
export interface RecentJob {
  id: string;
  toolId: string;
  /** Имена загруженных файлов. */
  files: string[];
  outputs: string[];
  /** Когда выполнено, мс. */
  at: number;
}

const STORAGE_KEY = 'recentJobs';
const LIMIT = 8;
/** Сколько дней сервер хранит задание (KEEP_JOBS в services/cleanup.py): дальше ссылка никуда не ведёт. */
const KEEP_DAYS = 14;
const listeners = new Set<() => void>();

const isStrings = (value: unknown) =>
  Array.isArray(value) && value.every((item) => typeof item === 'string');

/** Похожа ли запись из браузера на RecentJob: её могла оставить другая версия приложения. */
function isRecentJob(value: unknown): value is RecentJob {
  if (typeof value !== 'object' || value === null) return false;
  const job = value as Record<string, unknown>;
  return (
    typeof job.id === 'string' &&
    typeof job.toolId === 'string' &&
    typeof job.at === 'number' &&
    isStrings(job.files) &&
    isStrings(job.outputs)
  );
}

/** Разбирает сохранённый список; испорченные записи и задания, уже удалённые с сервера по сроку, пропускаются. */
function parse(raw: string | null): RecentJob[] {
  try {
    const list: unknown = JSON.parse(raw ?? '[]');
    const oldest = Date.now() - KEEP_DAYS * 24 * 60 * 60 * 1000;
    return Array.isArray(list) ? list.filter(isRecentJob).filter((job) => job.at > oldest) : [];
  } catch {
    return [];
  }
}

const getRaw = () => localStorage.getItem(STORAGE_KEY);

/** Ставит выполненное задание первым; повторный расчёт того же задания обновляет его запись. */
export function rememberJob(job: Job) {
  const entry: RecentJob = {
    id: job.id,
    toolId: job.tool_id,
    files: Object.values(job.inputs).flatMap((input) =>
      input.filenames.length > 0 ? input.filenames : [input.filename],
    ),
    outputs: job.outputs,
    at: Date.now(),
  };
  const list = [entry, ...parse(getRaw()).filter((item) => item.id !== job.id)].slice(0, LIMIT);
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(list));
  } catch {
    return; // хранилище браузера заполнено или закрыто: результат важнее списка
  }
  listeners.forEach((listener) => listener());
}

/** Очищает список; задания и файлы на сервере остаются. */
export function clearRecentJobs() {
  localStorage.removeItem(STORAGE_KEY);
  listeners.forEach((listener) => listener());
}

/** Подписка на изменения в этой вкладке и в других. */
function subscribe(listener: () => void) {
  listeners.add(listener);
  window.addEventListener('storage', listener);
  return () => {
    listeners.delete(listener);
    window.removeEventListener('storage', listener);
  };
}

/** Недавние задания, новые первыми. */
export function useRecentJobs(): RecentJob[] {
  const raw = useSyncExternalStore(subscribe, getRaw);
  return useMemo(() => parse(raw), [raw]);
}
