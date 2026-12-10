/** Тесты QueryState: данные, пустое состояние, ошибка. */
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { QueryState } from './QueryState';

/** Рендерит QueryState с заданным состоянием запроса . */
function renderState(query: { data?: string[]; isPending?: boolean; error?: Error | null }) {
  return render(
    <>
      <QueryState
        query={{
          data: query.data,
          isPending: query.isPending ?? false,
          error: query.error ?? null,
        }}
        empty="Пусто"
      >
        {(items) => (
          <ul>
            {items.map((i) => (
              <li key={i}>{i}</li>
            ))}
          </ul>
        )}
      </QueryState>
    </>,
  );
}

describe('QueryState', () => {
  it('показывает данные', () => {
    renderState({ data: ['КЖ'] });
    expect(screen.getByText('КЖ')).toBeInTheDocument();
  });

  it('показывает пустое состояние для пустого списка', () => {
    renderState({ data: [] });
    expect(screen.getByText('Пусто')).toBeInTheDocument();
  });

  it('показывает ошибку', () => {
    renderState({ error: new Error('Сервер недоступен') });
    expect(screen.getByText('Сервер недоступен')).toBeInTheDocument();
  });
});
