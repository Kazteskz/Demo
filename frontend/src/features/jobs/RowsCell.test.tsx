/** Тесты ячейки «Строки»: короткий список целиком, длинный раскрывается по нажатию. */
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { RowsCell } from './RowsCell';

describe('RowsCell', () => {
  it('короткий список показывает целиком', () => {
    render(<RowsCell rows={[3, 4, 8]} />);
    expect(screen.getByText('3–4, 8')).toBeInTheDocument();
  });

  it('длинный список раскрывается по нажатию', () => {
    render(<RowsCell rows={[1, 3, 5, 7, 9, 11, 13]} />);
    expect(screen.getByText('1, 3, 5, 7, 9')).toBeInTheDocument();
    fireEvent.click(screen.getByText('и ещё 2'));
    expect(screen.getByText('1, 3, 5, 7, 9, 11, 13')).toBeInTheDocument();
  });
});
