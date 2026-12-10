/** Таблица найденных проблем во входных файлах: что не так, где (лист, строки, столбцы) и как исправить. */
import { Table, Tag } from 'antd';
import type { ColumnsType } from 'antd/es/table';
import type { Issue } from '@/shared/api/types';
import { groupIssues, type IssueGroup } from './groupIssues';
import { RowsCell } from './RowsCell';

const columns: ColumnsType<IssueGroup> = [
  {
    title: 'Тип',
    dataIndex: 'severity',
    width: 110,
    render: (severity: IssueGroup['severity']) =>
      severity === 'error' ? <Tag color="red">Ошибка</Tag> : <Tag color="gold">Внимание</Tag>,
    filters: [
      { text: 'Ошибки', value: 'error' },
      { text: 'Предупреждения', value: 'warning' },
    ],
    onFilter: (value, group) => group.severity === value,
  },
  { title: 'Что не так и как исправить', dataIndex: 'message' },
  { title: 'Лист', dataIndex: 'sheet', width: 200, render: (v: string | null) => v ?? '—' },
  {
    title: 'Строки',
    dataIndex: 'rows',
    width: 200,
    sorter: (a, b) => (a.rows[0] ?? 0) - (b.rows[0] ?? 0),
    render: (rows: number[]) => <RowsCell rows={rows} />,
  },
  {
    title: 'Столбец',
    dataIndex: 'columns',
    width: 110,
    render: (v: string[]) => (v.length ? v.join(', ') : '—'),
  },
];

/** Одинаковые проблемы (то же сообщение на том же листе) показываются одной строкой со списком строк Excel. */
export function IssuesTable({ issues }: { issues: Issue[] }) {
  return (
    <Table<IssueGroup>
      size="small"
      rowKey="key"
      columns={columns}
      dataSource={groupIssues(issues)}
      pagination={{ pageSize: 20, hideOnSinglePage: true, showSizeChanger: false }}
    />
  );
}
