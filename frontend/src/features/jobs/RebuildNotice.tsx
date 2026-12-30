/** Таблицу поправили, а остальные файлы построены по прежней: предупреждение и кнопка пересборки. */
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { Alert, Button } from 'antd';
import type { Job } from '@/shared/api/types';
import { rebuildJob } from './api';
import { rememberJob } from './recentStore';

/** label — надпись кнопки (ToolInfo.rebuild). После пересборки задание обновляется, и предупреждение исчезает. */
export function RebuildNotice({ job, label }: { job: Job; label: string }) {
  const client = useQueryClient();
  const rebuild = useMutation({
    mutationFn: () => rebuildJob(job.id),
    onSuccess: (next) => {
      client.setQueryData(['job', next.id], next);
      rememberJob(next);
    },
  });
  return (
    <Alert
      type={rebuild.error ? 'error' : 'warning'}
      showIcon
      title={rebuild.error?.message ?? 'Вы поправили таблицу, а чертёж построен по прежней.'}
      action={
        <Button type="primary" loading={rebuild.isPending} onClick={() => rebuild.mutate()}>
          {label}
        </Button>
      }
    />
  );
}
