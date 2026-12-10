/** Загрузка списка инструментов из GET /api/tools. */
import { useQuery } from '@tanstack/react-query';
import { api, unwrap } from '@/shared/api/client';
import type { ToolInfo } from '@/shared/api/types';

/** Все инструменты; кэшируется по ключу ['tools']. */
export function useTools() {
  return useQuery({
    queryKey: ['tools'],
    queryFn: async (): Promise<ToolInfo[]> => unwrap(await api.GET('/api/tools')),
  });
}

/** Один инструмент по id из общего списка; data = undefined, если такого нет. */
export function useTool(toolId: string) {
  const query = useTools();
  return { ...query, data: query.data?.find((tool) => tool.id === toolId) };
}
