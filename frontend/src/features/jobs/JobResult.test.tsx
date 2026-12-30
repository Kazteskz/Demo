/** Тесты экрана результата: предупреждения запуска видны рядом с файлами. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import type { Issue, Job, ToolInfo } from '@/shared/api/types';
import * as api from './api';
import { JobResult } from './JobResult';
import { passedFiles } from './nextFile';

/** Выполненное задание с заданными предупреждениями запуска. */
function doneJob(run_issues: Issue[] = []): Job {
  return {
    id: '1',
    tool_id: 'a3-format',
    status: 'done',
    created_at: '',
    inputs: {},
    issues: [],
    run_issues,
    edited: {},
    outputs: ['1-2.xlsx'],
    defaults: {},
    options: {},
    notes: [],
    stale: false,
    params: {},
  };
}

/** Рендерит результат с заданными предупреждениями запуска. */
function renderResult(run_issues: Issue[]) {
  return render(<JobResult job={doneJob(run_issues)} />);
}

describe('JobResult', () => {
  it('показывает предупреждения запуска', () => {
    renderResult([
      { severity: 'warning', code: 'a3.file_name', message: 'Имя отличается', value: '1-2' },
    ]);
    expect(screen.getByText('Проверьте предупреждения')).toBeInTheDocument();
    expect(screen.getByText('Имя отличается')).toBeInTheDocument();
  });

  it('после правки таблицы предлагает пересобрать чертёж', async () => {
    const job = { ...doneJob(), stale: true, notes: ['Строк на листе А3: 5 из 31.'] };
    const rebuild = vi.spyOn(api, 'rebuildJob').mockResolvedValue({ ...job, stale: false });
    render(
      <QueryClientProvider client={new QueryClient()}>
        <JobResult job={job} editable rebuild="Пересобрать DXF" />
      </QueryClientProvider>,
    );
    expect(screen.getByText('Строк на листе А3: 5 из 31.')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Пересобрать DXF' }));
    await vi.waitFor(() => expect(rebuild).toHaveBeenCalledWith('1'));
  });

  it('без предупреждений таблицы нет', () => {
    renderResult([]);
    expect(screen.queryByText('Проверьте предупреждения')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Дальше/ })).not.toBeInTheDocument();
  });

  const next = (from_chain: boolean) =>
    ({
      id: 'signal-master',
      title: 'Мастер сигналов',
      section: 'signals',
      inputs: [{ key: 'signals', from_chain }],
    }) as ToolInfo;

  /** Страница следующего инструмента: показывает, какой файл ей передали. */
  function NextPage() {
    const files = passedFiles(useLocation().state, next(true));
    return <>Передан: {files.signals?.[0]?.name ?? 'ничего'}</>;
  }

  /** Рендерит результат с кнопкой «Дальше» и нажимает её. */
  function goNext(job: Job, tool: ToolInfo) {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <Routes>
            <Route path="/" element={<JobResult job={job} nextTool={tool} />} />
            <Route path="/signals/tools/signal-master" element={<NextPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );
    fireEvent.click(screen.getByRole('button', { name: /Дальше: Мастер сигналов/ }));
  }

  it('«Дальше» без поля для файла только открывает следующий инструмент', async () => {
    goNext(doneJob(), next(false));
    expect(await screen.findByText('Передан: ничего')).toBeInTheDocument();
  });

  it('«Дальше» передаёт таблицу, правленую — если она есть', async () => {
    const getOutput = vi
      .spyOn(api, 'getOutput')
      .mockImplementation((_, name) => Promise.resolve(new File(['x'], name)));
    const copy = '1-2 (правка).xlsx';
    goNext({ ...doneJob(), outputs: ['1-2.xlsx', copy], edited: { '1-2.xlsx': copy } }, next(true));
    expect(await screen.findByText(`Передан: ${copy}`)).toBeInTheDocument();
    expect(getOutput).toHaveBeenCalledWith('1', copy);
  });

  it('предупреждения проверки входных файлов свёрнуты и раскрываются', () => {
    const issues: Issue[] = [
      { severity: 'warning', code: 'file.name', message: 'Имя не по шаблону' },
    ];
    render(<JobResult job={{ ...doneJob(), issues }} />);
    expect(screen.queryByText('Имя не по шаблону')).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /проверки входных файлов \(1\)/ }));
    expect(screen.getByText('Имя не по шаблону')).toBeInTheDocument();
  });
});
