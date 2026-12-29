/** Ячейка «Значение» в таблице проблем: первые значения списком, остальные раскрываются по нажатию. */
import { useState } from 'react';
import { MoreToggle } from './MoreToggle';

/** Сколько первых значений показывать прямо в таблице. */
const VISIBLE = 3;

/** Значения по одному в строке, строки через одну подсвечены; если их больше трёх — кнопка «и ещё N», которая раскрывает весь список. */
export function ValuesCell({ values }: { values: string[] }) {
  const [open, setOpen] = useState(false);
  if (values.length === 0) return <>—</>;

  return (
    <>
      <div className="max-h-96 overflow-y-auto">
        {(open ? values : values.slice(0, VISIBLE)).map((value) => (
          <div key={value} className="rounded px-2 py-0.5 odd:bg-blue-50 dark:odd:bg-blue-950">
            {value}
          </div>
        ))}
      </div>
      {values.length > VISIBLE && (
        <MoreToggle hidden={values.length - VISIBLE} open={open} onToggle={() => setOpen(!open)} />
      )}
    </>
  );
}
