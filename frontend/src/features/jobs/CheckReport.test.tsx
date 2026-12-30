/** Тесты отчёта проверки: итог по ошибкам и предупреждениям, столбцы и отбор таблицы проблем. */
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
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
    options: {},
    notes: [],
    stale: false,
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

/** Рендерит отчёт задания. */
function renderReport(j: Job) {
  return render(<CheckReport job={j} />);
}

describe('CheckReport', () => {
  it('при ошибках показывает их число и проблему', () => {
    renderReport(job('invalid', [error]));
    expect(screen.getByText('Найдено ошибок: 1')).toBeInTheDocument();
    expect(screen.getByText('Русская «Е» в номере')).toBeInTheDocument();
    expect(screen.getByText('Ошибка')).toBeInTheDocument();
    // Пустые у всех проблем столбцы скрыты
    expect(screen.getByRole('columnheader', { name: /Строки/ })).toBeInTheDocument();
    expect(screen.queryByText('Лист')).not.toBeInTheDocument();
  });

  it('с предупреждениями сообщает, что ошибок нет', () => {
    renderReport(job('ready', [warning]));
    expect(screen.getByText('Ошибок нет, предупреждений: 1')).toBeInTheDocument();
    expect(screen.getByText('Предупреждение')).toBeInTheDocument();
  });

  it('отбирает проблемы по типу и по тексту значения', () => {
    const many = Array.from({ length: 6 }, (_, i): Issue => ({
      ...warning,
      message: `Замечание ${i}`,
      value: `=D00+W${i}`,
    }));
    renderReport(job('invalid', [error, ...many]));
    fireEvent.click(screen.getByText('Ошибки (1)'));
    expect(screen.queryByText('Замечание 3')).not.toBeInTheDocument();
    expect(screen.getByText('Показано 1 из 7')).toBeInTheDocument();

    fireEvent.click(screen.getByText('Все (7)'));
    const search = screen.getByRole('textbox', { name: 'Поиск по проблемам' });
    fireEvent.change(search, { target: { value: '=d00+w3' } });
    expect(screen.getByText('Замечание 3')).toBeInTheDocument();
    expect(screen.queryByText('Замечание 2')).not.toBeInTheDocument();
  });
});
