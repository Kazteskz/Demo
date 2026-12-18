/** Тесты ячейки «Значение»: короткий список целиком, длинный — раскрывается по нажатию. */
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { ValuesCell } from './ValuesCell';

describe('ValuesCell', () => {
  it('короткий список показывает целиком', () => {
    render(<ValuesCell values={['=X00+W4', '=D00+RR']} />);
    expect(screen.getByText('=X00+W4')).toBeInTheDocument();
    expect(screen.getByText('=D00+RR')).toBeInTheDocument();
  });

  it('длинный список раскрывается и сворачивается по нажатию', () => {
    render(<ValuesCell values={['a', 'b', 'c', 'd', 'e']} />);
    expect(screen.getByText('и ещё 2')).toBeInTheDocument();
    expect(screen.queryByText('e')).not.toBeInTheDocument();

    fireEvent.click(screen.getByText('и ещё 2'));
    expect(screen.getByText('e')).toBeInTheDocument();
    fireEvent.click(screen.getByText('Свернуть'));
    expect(screen.queryByText('e')).not.toBeInTheDocument();
  });

  it('пустой список — прочерк', () => {
    render(<ValuesCell values={[]} />);
    expect(screen.getByText('—')).toBeInTheDocument();
  });
});
