/** Ячейка «Строки» в таблице проблем: короткий список, полный — во всплывающей подсказке. */
import { Tooltip, Typography } from 'antd';
import { formatRows } from './groupIssues';

/** Сколько первых строк показывать прямо в таблице, чтобы она не растягивалась. */
const VISIBLE = 5;

/** Показывает до 5 строк (диапазоны сжимаются) и «ещё N» с подсказкой, где перечислены все. */
export function RowsCell({ rows }: { rows: number[] }) {
  if (rows.length === 0) return <>—</>;
  if (rows.length <= VISIBLE) return <>{formatRows(rows)}</>;

  const hidden = rows.length - VISIBLE;
  return (
    <Tooltip title={`Строки: ${formatRows(rows)}`} classNames={{ root: 'max-w-md' }}>
      <span className="cursor-help">
        {formatRows(rows.slice(0, VISIBLE))}
        <Typography.Text type="secondary" className="whitespace-nowrap">
          {` и ещё ${hidden}`}
        </Typography.Text>
      </span>
    </Tooltip>
  );
}
