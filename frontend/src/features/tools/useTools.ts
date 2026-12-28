/** Загрузка списка инструментов из GET /api/tools. */
import { queryOptions, useQuery } from '@tanstack/react-query';
import { api, unwrap } from '@/shared/api/client';
import type { ToolInfo, ToolSection } from '@/shared/api/types';

/** Один запрос на все инструменты (ключ ['tools']): список и страница инструмента берут его из кэша. */
const toolsQuery = queryOptions({
  queryKey: ['tools'],
  queryFn: async (): Promise<ToolInfo[]> => unwrap(await api.GET('/api/tools')),
});

/** Инструменты раздела шапки («КЖ», «Смета», «Обследование», «Сигналы», «Архив») в порядке регистрации на бэкенде. */
export function useTools(section: ToolSection) {
  return useQuery({ ...toolsQuery, select: (tools) => tools.filter((t) => t.section === section) });
}

/** Адрес страницы инструмента: инструменты остальных разделов живут под адресом своего раздела
 * (/estimate, /survey, /signals, /archive), чтобы в шапке горел их раздел; «КЖ» — под корнем. */
export function toolPath(tool: Pick<ToolInfo, 'id' | 'section'>): string {
  return tool.section === 'kj' ? `/tools/${tool.id}` : `/${tool.section}/tools/${tool.id}`;
}

/** Один инструмент по id из общего списка; data = undefined, если такого нет. */
export function useTool(toolId: string) {
  return useQuery({ ...toolsQuery, select: (tools) => tools.find((tool) => tool.id === toolId) });
}
