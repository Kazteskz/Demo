/** Отбор проблем в таблице: по типу и по тексту. */
import { useState } from 'react';
import type { IssueGroup } from './groupIssues';

export type SeverityFilter = 'all' | IssueGroup['severity'];

/** Есть ли искомый текст (в нижнем регистре) в сообщении, файле, листе или значениях. */
function matches(group: IssueGroup, query: string): boolean {
  return [group.message, group.file, group.sheet, ...group.values].some((text) =>
    text?.toLowerCase().includes(query),
  );
}

/** found — проблемы, подходящие под выбранный тип и поиск; регистр не важен. */
export function useIssueFilter(groups: IssueGroup[]) {
  const [severity, setSeverity] = useState<SeverityFilter>('all');
  const [search, setSearch] = useState('');
  const query = search.trim().toLowerCase();
  const found = groups.filter(
    (group) =>
      (severity === 'all' || group.severity === severity) && (!query || matches(group, query)),
  );
  return { found, severity, setSeverity, search, setSearch };
}

export type IssueFilter = ReturnType<typeof useIssueFilter>;
