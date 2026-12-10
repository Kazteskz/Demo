/** Загрузка названия приложения и статуса сервера из GET /api/meta. */
import { useQuery } from '@tanstack/react-query';
import { api, unwrap } from './client';
import type { AppMeta } from './types';

/** Название приложения; загружается один раз за сессию. */
export function useAppMeta() {
  return useQuery({
    queryKey: ['meta'],
    queryFn: async (): Promise<AppMeta> => unwrap(await api.GET('/api/meta')),
    staleTime: Infinity,
  });
}
