/** Тесты недавних заданий: порядок, ссылки, предел списка, очистка и испорченные записи. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { beforeEach, describe, expect, it } from 'vitest';
import type { Job, ToolInfo } from '@/shared/api/types';
import { rememberJob } from './recentStore';
import { RecentJobs } from './RecentJobs';

const tool = { id: 'gks', title: 'ГКС', section: 'kj', icon: 'list' } as ToolInfo;

/** Выполненное задание инструмента «ГКС» с файлами результата outputs. */
function job(id: string, outputs = ['out.xlsx'], filenames: string[] = []): Job {
  const input = { filename: `${id}.pdf`, filenames, sheets: [], sheet: null };
  return { id, tool_id: tool.id, inputs: { kj: input }, outputs } as unknown as Job;
}

/** Рендерит блок; список инструментов уже в кэше. */
function renderRecent() {
  const client = new QueryClient({ defaultOptions: { queries: { staleTime: Infinity } } });
  client.setQueryData(['tools'], [tool]);
  return render(
    <MemoryRouter>
      <QueryClientProvider client={client}>
        <RecentJobs />
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

describe('RecentJobs', () => {
  beforeEach(() => localStorage.clear());

  it('новые первыми, пересчитанное задание не повторяется', () => {
    rememberJob(job('a'));
    rememberJob(job('b', ['1.xlsx', '2.pdf'], ['x.xls', 'y.xls']));
    rememberJob(job('a', ['new.xlsx']));
    renderRecent();

    const links = screen.getAllByRole('link', { name: 'ГКС' });
    expect(links.map((link) => link.getAttribute('href'))).toEqual([
      '/tools/gks?job=a',
      '/tools/gks?job=b',
    ]);
    expect(screen.getByRole('link', { name: 'Скачать «new.xlsx»' })).toHaveAttribute(
      'href',
      '/api/jobs/a/files/new.xlsx',
    );
    expect(screen.getByRole('button', { name: /Скачать \(2\)/ })).toBeInTheDocument();
    expect(screen.getByText('x.xls и ещё 1')).toBeInTheDocument();
  });

  it('хранит последние восемь, список очищается', () => {
    for (let i = 0; i < 10; i++) rememberJob(job(`j${i}`));
    renderRecent();
    expect(screen.getAllByRole('link', { name: 'ГКС' })).toHaveLength(8);
    fireEvent.click(screen.getByRole('button', { name: 'Очистить список' }));
    expect(screen.queryByText('Недавние задания')).not.toBeInTheDocument();
  });

  it.each(['не json', '{}', '[null, {"id": 1}]'])('испорченная запись %s не мешает', (raw) => {
    localStorage.setItem('recentJobs', raw);
    renderRecent();
    expect(screen.queryByText('Недавние задания')).not.toBeInTheDocument();
  });
});
