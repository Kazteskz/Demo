/** Группа полей в левой панели рабочей области: заголовок и содержимое, без отдельной карточки. */
import type { ReactNode } from 'react';

/** Группы разделяет тонкая линия (Workspace). */
export function PanelSection({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-3 px-5 py-4">
      <h2 className="m-0 text-sm font-semibold text-ink">{title}</h2>
      {children}
    </section>
  );
}
