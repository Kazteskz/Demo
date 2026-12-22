/** Тесты экрана результата: предупреждения запуска видны рядом с файлами. */
import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { Issue, Job } from '@/shared/api/types';
import { JobResult } from './JobResult';

/** Рендерит выполненное задание с заданными предупреждениями запуска. */
function renderResult(run_issues: Issue[]) {
  const job: Job = {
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
  return render(<JobResult job={job} onReset={vi.fn()} />);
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
  });
});
