/** Поля параметров: текст, дата и число показываются своими полями, пустое обязательное подсвечено. */
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { App } from 'antd';
import { describe, expect, it, vi } from 'vitest';
import type { ToolParam } from '@/shared/api/types';
import { ParamsForm } from './ParamsForm';

const signature: ToolParam = {
  key: 'gip_signature',
  title: 'Роспись: ГИП',
  type: 'image',
  description: '',
  options: [],
  multiline: false,
  required: false,
  default: '',
  step: 1,
  unit: '',
};

const base = { description: '', options: [], multiline: false, required: true, step: 1, unit: '' };
const params: ToolParam[] = [
  { ...base, key: 'code', title: 'Шифр', type: 'text' },
  { ...base, key: 'gip', title: 'ГИП', type: 'text', required: false, default: 'Иванов' },
  { ...base, key: 'date', title: 'Дата', type: 'date', default: '2026-12-17' },
  { ...base, key: 'year', title: 'Год', type: 'number', default: 2026 },
];

describe('ParamsForm', () => {
  it('показывает поля по типу и отдаёт введённый текст', () => {
    const onChange = vi.fn();
    const values = { code: null, gip: '', date: '2026-12-17', year: 2026 };
    render(<ParamsForm params={params} values={values} disabled={false} onChange={onChange} />);

    expect(screen.getByLabelText('Дата')).toHaveValue('17.12.2026');
    expect(screen.getByLabelText('Год')).toHaveValue('2026');
    expect(screen.getAllByText('Укажите значение.')).toHaveLength(1);

    fireEvent.change(screen.getByLabelText('Шифр'), { target: { value: '1/2-СС' } });
    expect(onChange).toHaveBeenCalledWith('code', '1/2-СС');
  });

  it('галочки: одна отдаёт 1 или 0, несколько — отмеченные по строке в порядке списка', () => {
    const onChange = vi.fn();
    const flags: ToolParam[] = [
      { ...base, key: 'title', title: 'Заголовок', type: 'flag', default: 0 },
      { ...base, key: 'notes', title: 'Примечания', type: 'multi' },
    ];
    const options = {
      notes: [
        { value: 'Новый', label: 'Новый — 5' },
        { value: 'Старый', label: 'Старый — 2' },
      ],
    };
    const props = { params: flags, options, disabled: false, onChange };
    const { rerender } = render(<ParamsForm {...props} values={{ title: 0, notes: 'Старый' }} />);
    fireEvent.click(screen.getByLabelText('Заголовок'));
    expect(onChange).toHaveBeenLastCalledWith('title', 1);
    fireEvent.click(screen.getByLabelText('Новый — 5'));
    expect(onChange).toHaveBeenLastCalledWith('notes', 'Новый\nСтарый');

    rerender(<ParamsForm {...props} values={{ title: 1, notes: '' }} />);
    expect(screen.getByText(/Укажите значение/)).toBeInTheDocument();
  });

  it('выбор из списка показывает все варианты и отдаёт выбранный', () => {
    const onChange = vi.fn();
    const title: ToolParam = {
      ...base,
      key: 'title',
      title: 'Название документа',
      type: 'select',
      options: ['Демонтируемые', 'Новые'],
    };
    render(
      <ParamsForm
        params={[title]}
        values={{ title: 'Новые' }}
        disabled={false}
        onChange={onChange}
      />,
    );
    expect(screen.getByLabelText('Новые')).toBeChecked();
    fireEvent.click(screen.getByLabelText('Демонтируемые'));
    expect(onChange).toHaveBeenCalledWith('title', 'Демонтируемые');
  });

  it('загружает роспись картинкой и убирает её', async () => {
    const onChange = vi.fn();
    const form = (value: string) => (
      <App>
        <ParamsForm
          params={[signature]}
          values={{ gip_signature: value }}
          disabled={false}
          onChange={onChange}
        />
      </App>
    );
    const { container, rerender } = render(form(''));
    // antd пересоздаёт поле после каждого выбора файла
    const input = () => container.querySelector('input[type=file]')!;
    fireEvent.change(input(), {
      target: { files: [new File(['x'], 'b.png', { type: 'image/gif' })] },
    });
    expect(await screen.findByText('Нужна картинка PNG или JPG')).toBeInTheDocument();
    expect(onChange).not.toHaveBeenCalled();

    fireEvent.change(input(), {
      target: { files: [new File(['x'], 'a.png', { type: 'image/png' })] },
    });
    await waitFor(() =>
      expect(onChange).toHaveBeenCalledWith('gip_signature', 'data:image/png;base64,eA=='),
    );

    rerender(form('data:image/png;base64,eA=='));
    fireEvent.click(screen.getByLabelText('Убрать: Роспись: ГИП'));
    expect(onChange).toHaveBeenLastCalledWith('gip_signature', '');
  });
});
