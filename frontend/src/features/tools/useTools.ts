/** Загрузка списка инструментов из GET /api/tools. */
import { queryOptions, useQuery } from '@tanstack/react-query';
import { api, unwrap } from '@/shared/api/client';
import type { ToolInfo } from '@/shared/api/types';

/** Один запрос на все инструменты (ключ ['tools']): список и страница инструмента берут его из кэша. */
const toolsQuery = queryOptions({
  queryKey: ['tools'],
  queryFn: async (): Promise<ToolInfo[]> => unwrap(await api.GET('/api/tools')),
});

/** Все инструменты. */
export function useTools() {
  return useQuery(toolsQuery);
}

/** Один инструмент по id из общего списка; data = undefined, если такого нет. */
export function useTool(toolId: string) {
  return useQuery({ ...toolsQuery, select: (tools) => tools.find((tool) => tool.id === toolId) });
}
