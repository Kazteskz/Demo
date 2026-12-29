/** Тесты правки таблицы: выбор из списка, ввод, отмена, защита формул и шапки, сохранение, закрытие. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { App } from 'antd';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { Job, SheetPreview } from '@/shared/api/types';
import * as api from '../api';
import { PreviewModal } from './PreviewModal';

const NAME = 'Сигналы.xlsx';
const COPY = 'Сигналы (правка).xlsx';

/** Лист: шапка и строка «ответ (список ДА/НЕТ), клемма, формула». */
function sheet(answer: string, pin: string): SheetPreview {
  const cells = (texts: string[]) =>
    texts.map((text, i) => ({ col: i + 1, text, style: 0, pending: false }));
  return {
    name: 'Сигналы',
    columns: [1, 2, 3].map((index) => ({ index, letter: 'ABC'[index - 1]!, width: 100 })),
    rows: [
      { number: 1, height: null, cells: cells(['Переносить', 'Клемма', 'Итог']) },
      { number: 2, height: null, cells: cells([answer, pin, '10']) },
    ],
    merges: [],
    styles: [],
    header_row: 1,
    gridlines: true,
    truncated: false,
    choices: [{ top: 2, left: 1, bottom: 2, right: 1, values: ['ДА', 'НЕТ'] }],
    formulas: [{ row: 2, col: 3 }],
  };
}

const onClose = vi.fn();

/** Открывает окно и включает правку. */
async function openEditor() {
  const client = new QueryClient();
  const ui = (editable: boolean) => (
    <App>
      <QueryClientProvider client={client}>
        <PreviewModal jobId="1" filename={NAME} editable={editable} onClose={onClose} />
      </QueryClientProvider>
    </App>
  );
  const { rerender } = render(ui(true));
  await screen.findByText('X1:7');
  fireEvent.click(screen.getByRole('button', { name: /Редактировать/ }));
  /** Как после первого сохранения: сам результат больше не правится. */
  return { lockOriginal: () => rerender(ui(false)) };
}

/** Меняет текст клеммы и принимает его клавишей key. */
function typePin(text: string, key = 'Enter') {
  fireEvent.doubleClick(screen.getByTitle('X1:7'));
  const field = screen.getByRole('textbox', { name: 'Ячейка 2:2' });
  fireEvent.change(field, { target: { value: text } });
  fireEvent.keyDown(field, { key });
}

describe('PreviewModal: правка', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    onClose.mockReset();
    localStorage.clear();
    vi.spyOn(api, 'getPreview').mockImplementation((_, name) =>
      Promise.resolve({ sheets: [name === COPY ? sheet('НЕТ', 'X1:8') : sheet('ДА', 'X1:7')] }),
    );
  });

  it('сохраняет ввод и выбор из списка, дальше открыта копия', async () => {
    const saved = {
      id: '1',
      tool_id: 't',
      inputs: {},
      outputs: [NAME, COPY],
      edited: { [NAME]: COPY },
    };
    const saveCells = vi.spyOn(api, 'saveCells').mockResolvedValue(saved as unknown as Job);
    const { lockOriginal } = await openEditor();
    typePin('X1:8');
    fireEvent.doubleClick(screen.getByTitle('ДА'));
    fireEvent.click(await screen.findByTitle('НЕТ'));
    fireEvent.click(screen.getByRole('button', { name: 'Сохранить (2)' }));

    expect(await screen.findByText(COPY)).toBeInTheDocument();
    expect(saveCells).toHaveBeenCalledWith('1', NAME, [
      { sheet: 'Сигналы', row: 2, col: 2, old: 'X1:7', text: 'X1:8' },
      { sheet: 'Сигналы', row: 2, col: 1, old: 'ДА', text: 'НЕТ' },
    ]);
    expect(screen.getByTitle('X1:8')).toBeInTheDocument();
    lockOriginal();
    expect(screen.getByRole('button', { name: /Редактировать/ })).toBeInTheDocument();
  });

  it('Esc и возврат прежнего текста — не правка; формула и шапка не меняются', async () => {
    await openEditor();
    typePin('X1:9', 'Escape');
    typePin('X1:7');
    fireEvent.doubleClick(screen.getByTitle('10'));
    fireEvent.doubleClick(screen.getByTitle('Клемма'));
    expect(screen.queryByRole('textbox', { name: /Ячейка/ })).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Сохранить' })).toBeDisabled();
  });

  it('ошибка сохранения видна, правки остаются', async () => {
    vi.spyOn(api, 'saveCells').mockRejectedValue(new Error('Ячейка изменилась'));
    await openEditor();
    typePin('X1:8');
    fireEvent.click(screen.getByRole('button', { name: 'Сохранить (1)' }));
    expect(await screen.findByText('Ячейка изменилась')).toBeInTheDocument();
    expect(screen.getByTitle('X1:8')).toBeInTheDocument();
  });

  it('закрытие с несохранёнными правками спрашивает', async () => {
    await openEditor();
    typePin('X1:8');
    fireEvent.click(screen.getByRole('button', { name: 'Close' }));
    expect(await screen.findAllByText('Закрыть без сохранения?')).not.toHaveLength(0);
    expect(onClose).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Закрыть' }));
    await waitFor(() => expect(onClose).toHaveBeenCalled());
  });
});
