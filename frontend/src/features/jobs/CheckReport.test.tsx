/** Тесты отчёта проверки: ошибки блокируют запуск, предупреждения — нет. */
import { render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { Issue, Job } from '@/shared/api/types';
import { CheckReport } from './CheckReport';

/** Задание с заданным статусом и проблемами. */
function job(status: Job['status'], issues: Issue[]): Job {
  return {
    id: '1',
    tool_id: 'sks-cable',
    status,
    created_at: '',
    inputs: {},
    issues,
    outputs: [],
    run_issues: [],
    edited: {},
    defaults: {},
    params: {},
  };
}

const error: Issue = {
  severity: 'error',
  code: 'endpoint.cyrillic',
  message: 'Русская «Е» в номере',
  row: 5,
};
const warning: Issue = { severity: 'warning', code: 'file.name', message: 'Имя не по шаблону' };

/** Рендерит отчёт с заглушками действий. */
function renderReport(j: Job) {
  return render(<CheckReport job={j} running={false} onRun={vi.fn()} onReset={vi.fn()} />);
}

describe('CheckReport', () => {
  it('при ошибках не даёт запустить и показывает проблему', () => {
    renderReport(job('invalid', [error]));
    expect(screen.getByText('Найдено ошибок: 1')).toBeInTheDocument();
    expect(screen.getByText('Русская «Е» в номере')).toBeInTheDocument();
    expect(screen.getByRole('img', { name: 'Ошибка' })).toBeInTheDocument();
    // Пустые у всех проблем столбцы скрыты
    expect(screen.getByText('Строки')).toBeInTheDocument();
    expect(screen.queryByText('Лист')).not.toBeInTheDocument();
    expect(screen.queryByText('Сформировать результат')).not.toBeInTheDocument();
  });

  it('с предупреждениями разрешает запуск', () => {
    renderReport(job('ready', [warning]));
    expect(screen.getByText('Ошибок нет, предупреждений: 1')).toBeInTheDocument();
    expect(screen.getByRole('img', { name: 'Предупреждение' })).toBeInTheDocument();
    expect(screen.getByText('Сформировать результат')).toBeInTheDocument();
  });
});
