/** Кнопки окна во время правки таблицы: подсказка, отмена и сохранение. */
import { Button, Popconfirm } from 'antd';
import type { TableEdits } from './useTableEdits';

/** Отмена спрашивает, только если есть что терять. */
export function EditFooter({ table }: { table: TableEdits }) {
  const cancel = (
    <Button disabled={table.saving} onClick={table.count ? undefined : table.discard}>
      Отменить
    </Button>
  );
  return (
    <div className="flex flex-wrap items-center justify-end gap-3">
      <span className="mr-auto text-left text-muted">
        Двойной щелчок — изменить ячейку, Enter — принять, Esc — отменить. Формулы и шапка не
        меняются.
      </span>
      {table.count ? (
        <Popconfirm
          title="Отменить несохранённые правки?"
          okText="Отменить правки"
          cancelText="Продолжить"
          onConfirm={table.discard}
        >
          {cancel}
        </Popconfirm>
      ) : (
        cancel
      )}
      <Button
        type="primary"
        disabled={!table.count}
        loading={table.saving}
        onClick={() => table.save()}
      >
        {table.count ? `Сохранить (${table.count})` : 'Сохранить'}
      </Button>
    </div>
  );
}
