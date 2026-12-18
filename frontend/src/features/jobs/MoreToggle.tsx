/** Кнопка «и ещё N» / «Свернуть» под сокращённым списком в таблице проблем. */
import { Button } from 'antd';

interface Props {
  hidden: number;
  open: boolean;
  onToggle: () => void;
}

/** hidden — сколько значений скрыто в свёрнутом виде; open — список раскрыт. */
export function MoreToggle({ hidden, open, onToggle }: Props) {
  return (
    <Button
      type="link"
      size="small"
      className="!h-auto !p-0"
      aria-expanded={open}
      onClick={onToggle}
    >
      {open ? 'Свернуть' : `и ещё ${hidden}`}
    </Button>
  );
}
