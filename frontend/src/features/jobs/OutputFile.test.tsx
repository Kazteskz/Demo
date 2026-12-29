/** Тесты готового файла: у каких файлов есть «глаз» и что он открывает. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import * as api from './api';
import { OutputFile } from './OutputFile';

const show = (name: string) =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <OutputFile jobId="1" name={name} />
    </QueryClientProvider>,
  );

describe('OutputFile', () => {
  it.each(['Схема.dxf', 'Листы.emp'])('чертёж %s показывается картинкой', (name) => {
    show(name);
    fireEvent.click(screen.getByRole('button', { name: /Посмотреть/ }));
    expect(screen.getByAltText(name)).toHaveAttribute('src', expect.stringMatching(/\/drawing$/));
  });

  it('PDF открывается в окне без скачивания', () => {
    show('КЖ. А3.pdf');
    fireEvent.click(screen.getByRole('button', { name: /Посмотреть/ }));
    expect(screen.getByTitle('КЖ. А3.pdf')).toHaveAttribute(
      'src',
      expect.stringContaining('?inline=true'),
    );
  });

  it('Excel показывается таблицей', async () => {
    vi.spyOn(api, 'getPreview').mockResolvedValue({
      sheets: [
        {
          name: 'КЖ',
          columns: [{ index: 1, letter: 'A', width: 100 }],
          rows: [
            { number: 1, height: null, cells: [{ col: 1, text: '№', style: 0, pending: false }] },
            { number: 2, height: null, cells: [{ col: 1, text: 'W1', style: 0, pending: false }] },
          ],
          merges: [],
          styles: [],
          header_row: 1,
          gridlines: true,
          truncated: false,
          choices: [],
          formulas: [],
        },
      ],
    });
    show('КЖ.xlsx');
    fireEvent.click(screen.getByRole('button', { name: /Посмотреть/ }));
    expect(await screen.findByText('W1')).toBeInTheDocument();
    expect(screen.getByText('Строк: 1')).toBeInTheDocument();
  });
});
