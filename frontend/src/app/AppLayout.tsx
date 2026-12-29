/** Общий каркас страниц: боковая панель навигации и область текущего маршрута. */
import { Outlet } from 'react-router';
import { Sidebar } from './Sidebar';

/** Прокручивается только область страницы, навигация остаётся на месте. */
export function AppLayout() {
  return (
    <div className="flex h-dvh bg-canvas text-ink">
      <Sidebar />
      <main className="flex min-w-0 flex-1 flex-col overflow-y-auto">
        <Outlet />
      </main>
    </div>
  );
}
