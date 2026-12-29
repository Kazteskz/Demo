/** Таблица найденных проблем во входных файлах: что не так, где (лист, строки, столбцы) и как исправить. */
import { Table } from 'antd';
import type { ColumnsType } from 'antd/es/table';
import { TableFrame } from '@/shared/ui/TableFrame';
import type { IssueGroup } from './groupIssues';
import { IssuesToolbar } from './IssuesToolbar';
import { RowsCell } from './RowsCell';
import { SeverityLabel } from './SeverityLabel';
import { useIssueFilter } from './useIssueFilter';
import { ValuesCell } from './ValuesCell';

const PAGE = 50;
const TEXT_WIDTH = 270; // меньше для текста проблемы и значений не оставляем: таблица прокручивается вбок

const columns: ColumnsType<IssueGroup> = [
  {
    title: 'Тип',
    dataIndex: 'severity',
    width: 150,
    fixed: 'start',
    render: (severity: IssueGroup['severity']) => <SeverityLabel severity={severity} />,
  },
  { title: 'Что не так и как исправить', dataIndex: 'message', fixed: 'start' },
  { title: 'Файл', dataIndex: 'file', width: 100, render: (v: string | null) => v ?? '—' },
  { title: 'Лист', dataIndex: 'sheet', width: 130, render: (v: string | null) => v ?? '—' },
  {
    title: 'Строки',
    dataIndex: 'rows',
    width: 90,
    align: 'right',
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
    width: TEXT_WIDTH,
    render: (values: string[]) => <ValuesCell values={values} />,
  },
];

/** Столбцы, в которых есть данные хотя бы у одной проблемы; содержимое ячеек прижато к верху. Если место
 * проблемы (файл, лист, строки) не указано, свободную ширину делят текст и значения. */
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
    .map((c, _, shown) => ({
      ...c,
      width: c.title === 'Значение' && shown.length <= 3 ? '36%' : c.width,
      onCell: () => ({ className: 'align-top' }),
    }));
}

/** Ширина, при которой помещаются все столбцы; уже — прокрутка вбок, тип и текст проблемы закреплены слева. */
function minWidth(shown: ColumnsType<IssueGroup>): number {
  return shown.reduce((sum, c) => sum + (typeof c.width === 'number' ? c.width : TEXT_WIDTH), 0);
}

/**
 * Проблемы, уже сведённые groupIssues (то же сообщение в том же файле и на том же листе), — одной строкой
 * со списком строк Excel. Столбец «Файл» — только если проблемы помечены файлом (инструмент с несколькими входами),
 * «Значение» — если у проблем есть значения (номер кабеля, код шкафа): длинный список раскрывается по нажатию.
 * Столбцы, пустые у всех проблем, скрываются: больше места тексту и значениям. Шапка закреплена при прокрутке.
 */
export function IssuesTable({ groups }: { groups: IssueGroup[] }) {
  const filter = useIssueFilter(groups);
  const shown = visibleColumns(groups);
  return (
    <div className="flex flex-col gap-2">
      <IssuesToolbar groups={groups} filter={filter} />
      <TableFrame>
        <Table<IssueGroup>
          size="small"
          rowKey="key"
          sticky
          scroll={{ x: minWidth(shown) }}
          columns={shown}
          dataSource={filter.found}
          locale={{ emptyText: 'Ничего не найдено' }}
          pagination={{ pageSize: PAGE, hideOnSinglePage: true, showSizeChanger: false }}
        />
      </TableFrame>
    </div>
  );
}
