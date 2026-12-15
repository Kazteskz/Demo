/** Объединение одинаковых проблем: одна запись на сообщение вместо строки таблицы на каждую ячейку. */
import type { Issue } from '@/shared/api/types';

/** Проблема со всеми строками и столбцами, где она встретилась. */
export interface IssueGroup {
  key: string;
  severity: Issue['severity'];
  message: string;
  /** Какой из входных файлов (у инструментов с несколькими входами), иначе null. */
  file: string | null;
  sheet: string | null;
  /** Номера строк Excel по возрастанию, без повторов; пусто — проблема относится к файлу целиком. */
  rows: number[];
  columns: string[];
  /** Значения из проблем (номер кабеля, код шкафа …) в порядке появления, без повторов. */
  values: string[];
}

/** Группирует по типу, файлу, листу и тексту сообщения; порядок групп — по первому появлению. */
export function groupIssues(issues: Issue[]): IssueGroup[] {
  const groups = new Map<string, IssueGroup>();
  for (const issue of issues) {
    const sheet = issue.sheet ?? null;
    const file = issue.file ?? null;
    const key = JSON.stringify([issue.severity, file, sheet, issue.message]);
    let group = groups.get(key);
    if (!group) {
      group = {
        key,
        severity: issue.severity,
        message: issue.message,
        file,
        sheet,
        rows: [],
        columns: [],
        values: [],
      };
      groups.set(key, group);
    }
    if (issue.row != null && !group.rows.includes(issue.row)) group.rows.push(issue.row);
    if (issue.column && !group.columns.includes(issue.column)) group.columns.push(issue.column);
    if (issue.value && !group.values.includes(issue.value)) group.values.push(issue.value);
  }
  const result = [...groups.values()];
  for (const group of result) group.rows.sort((a, b) => a - b);
  return result;
}

/** Сжимает номера строк в диапазоны: [5, 6, 7, 10] → «5–7, 10». */
export function formatRows(rows: number[]): string {
  const parts: string[] = [];
  let i = 0;
  while (i < rows.length) {
    let j = i;
    while (j + 1 < rows.length && rows[j + 1] === rows[j]! + 1) j++;
    parts.push(j > i ? `${rows[i]}–${rows[j]}` : String(rows[i]));
    i = j + 1;
  }
  return parts.join(', ');
}
