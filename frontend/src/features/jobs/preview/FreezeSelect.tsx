/** Закрепление первых столбцов листа: видно номер кабеля или код шкафа, когда таблица прокручена вбок. */
import { Select } from 'antd';
import type { SheetPreview } from '@/shared/api/types';

const MAX_COLUMNS = 8;
const MAX_WIDTH = 900; // более широкая закреплённая часть не оставит места остальным столбцам

interface Props {
  columns: SheetPreview['columns'];
  /** Сколько первых столбцов закреплено. */
  value: number;
  onChange: (count: number) => void;
}

/** Варианты «первые N столбцов», пока вместе они не шире MAX_WIDTH; последний столбец не закрепляется. */
function freezeOptions(columns: Props['columns']) {
  const options: { value: number; label: string }[] = [];
  let width = 0;
  for (const [i, column] of columns.slice(0, -1).entries()) {
    width += column.width;
    if (width > MAX_WIDTH || i >= MAX_COLUMNS) break;
    const label = i ? `Столбцы ${columns[0]?.letter}–${column.letter}` : `Столбец ${column.letter}`;
    options.push({ value: i + 1, label });
  }
  return options;
}

/** Закреплять нечего (столбец один или первый слишком широкий) — выбора нет. */
export function FreezeSelect({ columns, value, onChange }: Props) {
  const options = freezeOptions(columns);
  if (options.length === 0) return null;
  return (
    <label className="flex items-center gap-2 text-muted">
      Закрепить:
      <Select
        className="w-40"
        aria-label="Закреплённые столбцы"
        value={value}
        onChange={onChange}
        options={[{ value: 0, label: 'Не закреплять' }, ...options]}
      />
    </label>
  );
}
