/** Строки карточек на странице раздела: у каждой цепочки инструментов — своя; следующий шаг цепочки. */
import type { ToolInfo } from '@/shared/api/types';

/** Делит инструменты на строки: подряд идущие с одной цепочкой (или без цепочки) — вместе, порядок сохраняется. */
export function toolRows(tools: ToolInfo[]): ToolInfo[][] {
  const rows: ToolInfo[][] = [];
  for (const tool of tools) {
    const row = rows.at(-1);
    if (row && (row[0]?.chain ?? null) === (tool.chain ?? null)) row.push(tool);
    else rows.push([tool]);
  }
  return rows;
}

/** Подсказка у шага цепочки в навигации: название, номер шага и цепочка. */
export function stepTitle(tool: ToolInfo, step: number, steps: number): string {
  return `${tool.title} — шаг ${step} из ${steps}, «${tool.chain}»`;
}

/** Инструмент, который идёт в цепочке сразу после toolId; вне цепочки и после последнего шага — undefined. */
export function nextInChain(tools: ToolInfo[], toolId: string): ToolInfo | undefined {
  const row = toolRows(tools).find((items) => items.some((tool) => tool.id === toolId));
  if (!row?.[0]?.chain) return undefined;
  return row[row.findIndex((tool) => tool.id === toolId) + 1];
}
