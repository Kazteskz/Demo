/** Обёртка над AG Grid — единственное место, где он подключается. */
import { AllCommunityModule, ModuleRegistry, themeQuartz, type ColDef } from 'ag-grid-community';
import { AgGridReact } from 'ag-grid-react';

ModuleRegistry.registerModules([AllCommunityModule]);

interface Props<T> {
  rows: T[];
  columns: ColDef<T>[];
  height?: number | string;
}

/** Таблица с сортировкой, фильтром и изменением ширины столбцов; height — высота области. */
export function DataGrid<T>({ rows, columns, height = 500 }: Props<T>) {
  return (
    <div style={{ height }}>
      <AgGridReact<T>
        theme={themeQuartz}
        rowData={rows}
        columnDefs={columns}
        defaultColDef={{ sortable: true, filter: true, resizable: true }}
      />
    </div>
  );
}
