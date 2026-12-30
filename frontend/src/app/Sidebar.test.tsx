/** Тесты боковой панели: активный инструмент, сворачивание раздела и всей панели. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { beforeEach, describe, expect, it } from 'vitest';
import type { ToolInfo } from '@/shared/api/types';
import { Sidebar } from './Sidebar';

const tools = [
  { id: 'gks', title: 'ГКС', section: 'kj' },
  { id: 'ks-materials', title: 'КС материалы', section: 'kj' },
  { id: 'sks-cable', title: 'Кабель СКС', section: 'archive' },
  { id: 'smeta-task', title: 'Задание сметчику', section: 'estimate', chain: 'Спецификация' },
  { id: 'smeta-sheets', title: 'Оформление СВС', section: 'estimate', chain: 'Спецификация' },
  { id: 'cost-breakdown', title: 'Раскладка затрат', section: 'estimate' },
] as ToolInfo[];

/** Рендерит панель на странице address; список инструментов уже в кэше. */
function renderSidebar(address: string) {
  const client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
  client.setQueryData(['tools'], tools);
  client.setQueryData(['meta'], { name: 'Приложение', status: 'ok' });
  render(
    <MemoryRouter initialEntries={[address]}>
      <QueryClientProvider client={client}>
        <Sidebar />
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

describe('Sidebar', () => {
  beforeEach(() => {
    localStorage.clear();
    localStorage.setItem('sidebarCollapsed', 'false');
  });

  it('отмечает открытый инструмент; «Архив» закрыт', () => {
    renderSidebar('/kj/tools/gks');
    expect(screen.getByRole('link', { name: 'ГКС' })).toHaveAttribute('aria-current', 'page');
    expect(screen.getByRole('link', { name: 'Кабель СКС' })).toHaveClass('hidden');
    fireEvent.click(screen.getByRole('button', { name: 'Развернуть раздел «Архив»' }));
    expect(screen.getByRole('link', { name: 'Кабель СКС' })).not.toHaveClass('hidden');
  });

  it('в закрытом разделе остаётся виден открытый инструмент', () => {
    renderSidebar('/archive/tools/sks-cable');
    expect(screen.getByRole('link', { name: 'Кабель СКС' })).not.toHaveClass('hidden');
  });

  it('связывает линией шаги цепочки, а инструменты без цепочки — нет', () => {
    renderSidebar('/');
    const second = screen.getByRole('link', { name: 'Оформление СВС' });
    expect(second).toHaveAttribute('title', 'Оформление СВС — шаг 2 из 2, «Спецификация»');
    expect(screen.getAllByTestId('chain-step')).toHaveLength(2);
    fireEvent.click(screen.getByRole('button', { name: 'Свернуть раздел «Смета»' }));
    expect(screen.queryByTestId('chain-step')).not.toBeInTheDocument();
  });

  it('в свёрнутой панели связывает шаги цепочки во всплывающем списке', async () => {
    localStorage.setItem('sidebarCollapsed', 'true');
    renderSidebar('/');
    fireEvent.mouseEnter(screen.getByRole('link', { name: 'Смета' }));
    const second = await screen.findByRole('link', { name: 'Оформление СВС' });
    expect(second).toHaveAttribute('title', 'Оформление СВС — шаг 2 из 2, «Спецификация»');
    expect(screen.getAllByTestId('chain-step')).toHaveLength(2);
  });

  it('название ведёт на главную, «КЖ» — отдельный раздел и на главной не отмечен', () => {
    renderSidebar('/');
    expect(screen.getByRole('link', { name: 'Приложение' })).toHaveAttribute('href', '/');
    const section = screen.getByRole('link', { name: /КЖ$/ });
    expect(section).toHaveAttribute('href', '/kj');
    expect(section).toHaveClass('text-muted');
  });

  it('сворачивается до значков разделов и запоминает это', () => {
    renderSidebar('/');
    fireEvent.click(screen.getByRole('button', { name: 'Свернуть панель' }));
    expect(screen.queryByText('ГКС')).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Смета' })).toHaveAttribute('href', '/estimate');
    expect(localStorage.getItem('sidebarCollapsed')).toBe('true');
  });
});
