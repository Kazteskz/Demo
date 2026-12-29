/** Ячейка «Строки» в таблице проблем: короткий список, полный раскрывается по нажатию. */
import { useState } from 'react';
import { formatRows } from './groupIssues';
import { MoreToggle } from './MoreToggle';

/** Сколько первых строк показывать прямо в таблице, чтобы она не растягивалась. */
const VISIBLE = 5;

/** Показывает до 5 строк (диапазоны сжимаются) и кнопку «и ещё N», которая раскрывает все. */
export function RowsCell({ rows }: { rows: number[] }) {
  const [open, setOpen] = useState(false);
  if (rows.length === 0) return <>—</>;

  return (
    <>
      <div className="tabular-nums">{formatRows(open ? rows : rows.slice(0, VISIBLE))}</div>
      {rows.length > VISIBLE && (
        <MoreToggle hidden={rows.length - VISIBLE} open={open} onToggle={() => setOpen(!open)} />
      )}
    </>
  );
}
