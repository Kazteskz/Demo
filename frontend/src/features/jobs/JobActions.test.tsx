/** Тесты действий шага: когда можно проверить, запустить и пересчитать. */
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { Job } from '@/shared/api/types';
import { JobActions } from './JobActions';
import type { FlowStep, JobFlow } from './useJobFlow';

interface State {
  status?: Job['status'];
  edited?: Job['edited'];
  complete?: boolean;
  changed?: boolean;
  flow?: Partial<JobFlow>;
}

/** Рендерит действия шага step у инструмента с параметрами; возвращает заглушку запуска. */
function renderActions(step: FlowStep, state: State = {}) {
  const { status = 'ready', edited = {}, complete = true, changed = false, flow } = state;
  const start = vi.fn();
  const value = {
    step,
    job: step === 'upload' ? undefined : { status, edited, inputs: {} },
    params: { complete, changedSince: () => changed },
    start,
    ...flow,
  } as unknown as JobFlow;
  render(<JobActions flow={value} hasParams />);
  return start;
}

const button = (name: string) => screen.getByRole('button', { name });

describe('JobActions', () => {
  it('автоматическая проверка — без кнопки, после сбоя её можно повторить', () => {
    renderActions('upload', { flow: { canCheck: true } });
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
    expect(screen.getByText(/Проверка начнётся сама/)).toBeInTheDocument();

    renderActions('upload', { flow: { canCheck: true, error: new Error('Нет связи') } });
    expect(button('Проверить')).toBeEnabled();
  });

  it('с ошибками во входе запуска нет', () => {
    renderActions('check', { status: 'invalid' });
    expect(screen.queryByText('Сформировать результат')).not.toBeInTheDocument();
    expect(button('Загрузить исправленный файл')).toBeInTheDocument();
  });

  it('запуск — только с заполненными параметрами', () => {
    renderActions('check', { complete: false });
    expect(button('Сформировать результат')).toBeDisabled();
    expect(screen.getByText('Заполните обязательные параметры.')).toBeInTheDocument();
  });

  it('проверенное задание запускается', () => {
    const start = renderActions('check');
    fireEvent.click(button('Сформировать результат'));
    expect(start).toHaveBeenCalled();
  });

  it('пересчёт доступен после изменения параметров', () => {
    renderActions('result');
    expect(button('Пересчитать')).toBeDisabled();
  });

  it('пересчёт после правки спрашивает подтверждение', async () => {
    const start = renderActions('result', {
      changed: true,
      edited: { '1-2.xlsx': '1-2 (правка).xlsx' },
    });
    fireEvent.click(button('Пересчитать'));
    expect(await screen.findByText('Ваши правки пропадут')).toBeInTheDocument();
    expect(start).not.toHaveBeenCalled();
  });
});
