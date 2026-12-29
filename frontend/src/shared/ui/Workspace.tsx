/** Рабочая область инструмента: слева данные и запуск, справа отчёт или результат. */
import type { ReactNode } from 'react';

interface Props {
  /** Файлы и параметры. */
  side: ReactNode;
  /** Основное действие: всегда на виду под левой панелью. */
  actions: ReactNode;
  children: ReactNode;
}

/** На широком экране панели прокручиваются отдельно, на узком (до 1024 px) идут друг под другом. */
export function Workspace({ side, actions, children }: Props) {
  return (
    <div className="flex flex-col lg:min-h-0 lg:flex-1 lg:flex-row">
      <aside className="flex flex-col border-b border-line bg-surface lg:w-[clamp(380px,27vw,560px)] lg:shrink-0 lg:border-r lg:border-b-0">
        <div className="flex flex-col divide-y divide-line lg:min-h-0 lg:flex-1 lg:overflow-y-auto">
          {side}
        </div>
        <div className="border-t border-line px-5 py-3 empty:hidden">{actions}</div>
      </aside>
      {/* Отступы — внутри прокрутки: закреплённая шапка таблицы встаёт вплотную к верхнему краю */}
      <section className="min-w-0 flex-1 lg:overflow-y-auto">
        <div className="p-5">{children}</div>
      </section>
    </div>
  );
}
