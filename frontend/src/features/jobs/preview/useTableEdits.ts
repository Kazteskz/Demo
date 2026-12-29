/** Правка таблицы результата: режим, несохранённые правки и запись их в копию файла. */
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import type { CellEdit } from '@/shared/api/types';
import { getPreview, saveCells } from '../api';
import { rememberJob } from '../recentStore';
import { withEdit, type Edits } from './editContext';

/**
 * filename — открытый файл; после первого сохранения current — его копия «… (правка)», сам результат не меняется.
 * Пока есть несохранённые правки, браузер спрашивает перед закрытием вкладки.
 */
export function useTableEdits(jobId: string, filename: string) {
  const client = useQueryClient();
  const [current, setCurrent] = useState(filename);
  const [editing, setEditing] = useState(false);
  const [edits, setEdits] = useState<Edits>({});
  const count = Object.keys(edits).length;

  useEffect(() => {
    if (count === 0) return;
    const warn = (event: BeforeUnloadEvent) => event.preventDefault();
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [count]);

  const save = useMutation({
    mutationFn: async () => {
      const job = await saveCells(jobId, current, Object.values(edits));
      const copy = job.edited[current] ?? current;
      // Правки уже записаны: не загрузился просмотр — таблица обновится сама, это не ошибка сохранения
      const preview = await getPreview(jobId, copy).catch(() => undefined);
      return { job, copy, preview };
    },
    onSuccess: ({ job, copy, preview }) => {
      client.setQueryData(['job', job.id], job);
      rememberJob(job);
      if (preview) client.setQueryData(['preview', jobId, copy], preview);
      else void client.invalidateQueries({ queryKey: ['preview', jobId, copy] });
      setCurrent(copy);
      setEdits({});
      setEditing(false);
    },
  });

  return {
    current,
    editing,
    edits,
    count,
    saving: save.isPending,
    error: save.error,
    start: () => setEditing(true),
    change: (edit: CellEdit) => setEdits((all) => withEdit(all, edit)),
    save: () => save.mutate(),
    /** Выходит из правки без сохранения. */
    discard: () => {
      setEdits({});
      setEditing(false);
      save.reset();
    },
  };
}

export type TableEdits = ReturnType<typeof useTableEdits>;
