/** Ячейка «Значение» в таблице проблем: первые значения списком, все — во всплывающей подсказке. */
import { Tooltip, Typography } from 'antd';

/** Сколько первых значений показывать прямо в таблице. */
const VISIBLE = 3;

/** Значения по одному в строке; если их больше трёх — «и ещё N», полный список в подсказке. */
export function ValuesCell({ values }: { values: string[] }) {
  if (values.length === 0) return <>—</>;
  const shown = values.slice(0, VISIBLE).map((value) => <div key={value}>{value}</div>);
  if (values.length <= VISIBLE) return <>{shown}</>;

  const all = (
    <div className="max-h-80 overflow-y-auto">
      {values.map((value) => (
        <div key={value}>{value}</div>
      ))}
    </div>
  );
  return (
    <Tooltip title={all} classNames={{ root: 'max-w-lg' }}>
      <span className="cursor-help">
        {shown}
        <Typography.Text type="secondary" className="whitespace-nowrap">
          {`и ещё ${values.length - VISIBLE}`}
        </Typography.Text>
      </span>
    </Tooltip>
  );
}
