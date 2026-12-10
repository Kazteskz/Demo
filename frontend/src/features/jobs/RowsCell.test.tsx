/** Тесты ячейки «Строки»: короткий список целиком, длинный — с «ещё N». */
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { RowsCell } from './RowsCell';

describe('RowsCell', () => {
  it('короткий список показывает целиком', () => {
    render(<RowsCell rows={[3, 4, 8]} />);
    expect(screen.getByText('3–4, 8')).toBeInTheDocument();
  });

  it('длинный список обрезает и пишет, сколько скрыто', () => {
    render(<RowsCell rows={[1, 3, 5, 7, 9, 11, 13]} />);
    expect(screen.getByText('и ещё 2')).toBeInTheDocument();
  });
});
