/** Фильтр столбца в просмотре листа: значок в шапке и выбор значений во всплывающем окне. */
import { FilterFilled } from '@ant-design/icons';
import { Button, Popover, Select } from 'antd';

interface Props {
  letter: string;
  /** Значения столбца; считаются только при открытии окна. */
  options: () => string[];
  selected: string[];
  onChange: (values: string[]) => void;
}

/** Значок синий, когда фильтр включён; в списке значений есть поиск, пустые ячейки — «(пусто)». */
export function ColumnFilter({ letter, options, selected, onChange }: Props) {
  return (
    <Popover
      trigger="click"
      placement="bottom"
      destroyOnHidden
      content={() => (
        <Select
          mode="multiple"
          autoFocus
          defaultOpen
          popupMatchSelectWidth={480}
          allowClear
          className="w-96"
          placeholder="Выберите значения"
          aria-label={`Значения столбца ${letter}`}
          optionFilterProp="label"
          value={selected}
          onChange={onChange}
          options={options().map((value) => ({ value, label: value || '(пусто)' }))}
        />
      )}
    >
      <Button
        type="text"
        size="small"
        aria-label={`Фильтр столбца ${letter}`}
        icon={
          <FilterFilled
            className={
              selected.length
                ? '!text-blue-600 dark:!text-blue-400'
                : '!text-gray-300 dark:!text-slate-500'
            }
          />
        }
      />
    </Popover>
  );
}
