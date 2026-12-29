/** Тесты экрана результата: предупреждения запуска видны рядом с файлами. */
import { fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes } from 'react-router';
import { describe, expect, it, vi } from 'vitest';
import type { Issue, Job, ToolInfo } from '@/shared/api/types';
import { JobResult } from './JobResult';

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
    outputs: ['1-2.xlsx'],
    defaults: {},
    params: {},
  };
}

/** Рендерит результат с заданными предупреждениями запуска. */
function renderResult(run_issues: Issue[]) {
  return render(<JobResult job={doneJob(run_issues)} onReset={vi.fn()} />);
}

describe('JobResult', () => {
  it('показывает предупреждения запуска', () => {
    renderResult([
      { severity: 'warning', code: 'a3.file_name', message: 'Имя отличается', value: '1-2' },
    ]);
    expect(screen.getByText('Проверьте предупреждения')).toBeInTheDocument();
    expect(screen.getByText('Имя отличается')).toBeInTheDocument();
  });

  it('без предупреждений таблицы нет', () => {
    renderResult([]);
    expect(screen.queryByText('Проверьте предупреждения')).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Дальше/ })).not.toBeInTheDocument();
  });

  it('«Дальше» открывает следующий инструмент цепочки', () => {
    const next = { id: 'signal-master', title: 'Мастер сигналов', section: 'signals' } as ToolInfo;
    render(
      <MemoryRouter>
        <Routes>
          <Route
            path="/"
            element={<JobResult job={doneJob()} nextTool={next} onReset={vi.fn()} />}
          />
          <Route path="/signals/tools/signal-master" element="Следующий шаг" />
        </Routes>
      </MemoryRouter>,
    );
    fireEvent.click(screen.getByRole('button', { name: /Дальше: Мастер сигналов/ }));
    expect(screen.getByText('Следующий шаг')).toBeInTheDocument();
  });
});
