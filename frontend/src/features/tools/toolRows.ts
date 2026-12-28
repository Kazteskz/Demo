/** Строки карточек на странице раздела: у каждой цепочки инструментов — своя. */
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
