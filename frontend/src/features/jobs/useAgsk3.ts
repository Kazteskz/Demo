/** Выпуск АГСК-3 в программе: проверка нового на сайте и обновление. */
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, unwrap } from '@/shared/api/client';
import type { AgskStatus } from '@/shared/api/types';

const KEY = ['agsk3'];
/** Как часто спрашивать сервер, пока он скачивает выпуск, мс. */
const POLL_MS = 2000;

/** Состояние с сервера; refresh — сервер спросит сайт сейчас, а не раз в сутки. */
async function getStatus(refresh: boolean): Promise<AgskStatus> {
  return unwrap(await api.GET('/api/agsk3', { params: { query: { refresh } } }));
}

/**
 * Состояние справочника и действия. Загрузка идёт на сервере в фоне: страницу можно обновить или закрыть,
 * ход виден всем, кто её откроет. error — ошибка запроса; причина неудачной загрузки — в status.error.
 */
export function useAgsk3() {
  const client = useQueryClient();
  const query = useQuery({
    queryKey: KEY,
    queryFn: () => getStatus(false),
    refetchInterval: ({ state }) => (state.data?.updating ? POLL_MS : false),
  });
  const save = (status: AgskStatus) => client.setQueryData(KEY, status);
  const refresh = useMutation({ mutationFn: () => getStatus(true), onSuccess: save });
  const update = useMutation({
    mutationFn: async () => unwrap(await api.POST('/api/agsk3/update')),
    onSuccess: save,
  });

  return {
    status: query.data,
    checking: query.isPending || refresh.isPending,
    updating: update.isPending || (query.data?.updating ?? false),
    error: update.error ?? refresh.error ?? query.error,
    refresh: () => {
      update.reset();
      refresh.mutate();
    },
    update: () => {
      refresh.reset();
      update.mutate();
    },
  };
}
