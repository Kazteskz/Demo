/** Таблица найденных проблем во входных файлах: что не так, где (лист, строки, столбцы) и как исправить. */
import { Table } from 'antd';
import type { ColumnsType } from 'antd/es/table';
import type { IssueGroup } from './groupIssues';
import { RowsCell } from './RowsCell';
import { SeverityDot } from './SeverityDot';
import { ValuesCell } from './ValuesCell';

const columns: ColumnsType<IssueGroup> = [
  {
    // Без заголовка: столбец шириной с круг, в шапке — только значок фильтра
    title: '',
    dataIndex: 'severity',
    width: 40,
    align: 'center',
    render: (severity: IssueGroup['severity']) => <SeverityDot severity={severity} />,
    filters: [
      { text: 'Ошибки', value: 'error' },
      { text: 'Предупреждения', value: 'warning' },
    ],
    onFilter: (value, group) => group.severity === value,
  },
  { title: 'Что не так и как исправить', dataIndex: 'message' },
  { title: 'Файл', dataIndex: 'file', width: 110, render: (v: string | null) => v ?? '—' },
  { title: 'Лист', dataIndex: 'sheet', width: 130, render: (v: string | null) => v ?? '—' },
  {
    title: 'Строки',
    dataIndex: 'rows',
    width: 110,
    sorter: (a, b) => (a.rows[0] ?? 0) - (b.rows[0] ?? 0),
    render: (rows: number[]) => <RowsCell rows={rows} />,
  },
  {
    title: 'Столбец',
    dataIndex: 'columns',
    width: 110,
    render: (v: string[]) => (v.length ? v.join(', ') : '—'),
  },
  {
    title: 'Значение',
    dataIndex: 'values',
    width: 380,
    render: (values: string[]) => <ValuesCell values={values} />,
  },
];

/** Столбцы, в которых есть данные хотя бы у одной проблемы; содержимое ячеек прижато к верху. */
function visibleColumns(groups: IssueGroup[]): ColumnsType<IssueGroup> {
  const hidden = new Set<string>();
  if (!groups.some((g) => g.file)) hidden.add('file');
  if (!groups.some((g) => g.sheet)) hidden.add('sheet');
  if (!groups.some((g) => g.rows.length)) hidden.add('rows');
  if (!groups.some((g) => g.columns.length)) hidden.add('columns');
  if (!groups.some((g) => g.values.length)) hidden.add('values');
  return columns
    .filter(
      (c) => !('dataIndex' in c && typeof c.dataIndex === 'string' && hidden.has(c.dataIndex)),
    )
    .map((c) => ({ ...c, onCell: () => ({ className: 'align-top' }) }));
}

/**
 * Проблемы, уже сведённые groupIssues (то же сообщение в том же файле и на том же листе), — одной строкой
 * со списком строк Excel. Столбец «Файл» — только если проблемы помечены файлом (инструмент с несколькими входами),
 * «Значение» — если у проблем есть значения (номер кабеля, код шкафа): длинный список раскрывается по нажатию.
 * Столбцы, пустые у всех проблем, скрываются: больше места тексту и значениям.
 */
export function IssuesTable({ groups }: { groups: IssueGroup[] }) {
  return (
    <Table<IssueGroup>
      size="small"
      rowKey="key"
      columns={visibleColumns(groups)}
      dataSource={groups}
      pagination={{ pageSize: 20, hideOnSinglePage: true, showSizeChanger: false }}
    />
  );
}
