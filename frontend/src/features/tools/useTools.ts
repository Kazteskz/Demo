/** Загрузка списка инструментов из GET /api/tools. */
import { queryOptions, useQuery } from '@tanstack/react-query';
import { api, unwrap } from '@/shared/api/client';
import type { ToolInfo, ToolSection } from '@/shared/api/types';
import { nextInChain } from './toolRows';

/** Один запрос на все инструменты (ключ ['tools']): список и страница инструмента берут его из кэша. */
const toolsQuery = queryOptions({
  queryKey: ['tools'],
  queryFn: async (): Promise<ToolInfo[]> => unwrap(await api.GET('/api/tools')),
});

/** Все инструменты приложения. */
export function useAllTools() {
  return useQuery(toolsQuery);
}

/** Инструменты раздела шапки («КЖ», «Смета», «Обследование», «Сигналы», «Архив») в порядке регистрации на бэкенде. */
export function useTools(section: ToolSection) {
  return useQuery({ ...toolsQuery, select: (tools) => tools.filter((t) => t.section === section) });
}

/** Один инструмент по id из общего списка; data = undefined, если такого нет. */
export function useTool(toolId: string) {
  return useQuery({ ...toolsQuery, select: (tools) => tools.find((tool) => tool.id === toolId) });
}

/** Следующий инструмент цепочки после toolId; data = undefined, если его нет. */
export function useNextTool(toolId: string) {
  return useQuery({ ...toolsQuery, select: (tools) => nextInChain(tools, toolId) });
}
