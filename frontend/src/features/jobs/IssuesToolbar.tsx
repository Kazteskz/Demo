/** Отбор над таблицей проблем: ошибки или предупреждения и поиск. */
import { SearchOutlined } from '@ant-design/icons';
import { Input, Segmented } from 'antd';
import type { IssueGroup } from './groupIssues';
import type { IssueFilter, SeverityFilter } from './useIssueFilter';

const SEARCH_FROM = 6; // меньше проблем видно сразу, поиск не нужен

/** Тип — только если есть и ошибки, и предупреждения; для короткого списка панели нет. */
export function IssuesToolbar({ groups, filter }: { groups: IssueGroup[]; filter: IssueFilter }) {
  const errors = groups.filter((group) => group.severity === 'error').length;
  const warnings = groups.length - errors;
  const mixed = errors > 0 && warnings > 0;
  const searchable = groups.length >= SEARCH_FROM;
  if (!mixed && !searchable) return null;

  return (
    <div className="flex flex-wrap items-center gap-3">
      {searchable && (
        <Input
          allowClear
          className="w-72"
          prefix={<SearchOutlined />}
          placeholder="Поиск по сообщению и значению"
          aria-label="Поиск по проблемам"
          value={filter.search}
          onChange={(event) => filter.setSearch(event.target.value)}
        />
      )}
      {mixed && (
        <Segmented<SeverityFilter>
          aria-label="Тип проблемы"
          value={filter.severity}
          onChange={filter.setSeverity}
          options={[
            { value: 'all', label: `Все (${groups.length})` },
            { value: 'error', label: `Ошибки (${errors})` },
            { value: 'warning', label: `Предупреждения (${warnings})` },
          ]}
        />
      )}
      {filter.found.length !== groups.length && (
        <span className="text-muted">
          Показано {filter.found.length} из {groups.length}
        </span>
      )}
    </div>
  );
}
