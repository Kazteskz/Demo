/** Рамка таблицы antd: общий вид всех таблиц приложения. */
import type { ReactNode } from 'react';

/** clip, а не hidden: скругляет углы, но не мешает закреплённой шапке. Линию под последней строкой заменяет рамка. */
export function TableFrame({ children }: { children: ReactNode }) {
  return (
    <div className="overflow-clip rounded-lg border border-line bg-surface [&_tr:last-child>td]:border-b-0">
      {children}
    </div>
  );
}
