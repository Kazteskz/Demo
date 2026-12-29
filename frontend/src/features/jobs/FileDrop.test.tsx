/** Тесты поля загрузки: ссылка на шаблон только у входа с шаблоном, пометка необязательного входа. */
import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import type { ToolInput } from '@/shared/api/types';
import { FileDrop } from './FileDrop';

const input: ToolInput = {
  key: 'directory',
  title: 'Справочник шкафов',
  description: '',
  accept: ['.xlsx'],
  sheet_select: false,
  multiple: false,
  optional: false,
  from_chain: false,
};

function renderDrop(templateHref?: string, current: ToolInput = input) {
  render(
    <FileDrop
      input={current}
      files={[]}
      disabled={false}
      templateHref={templateHref}
      onSelect={() => {}}
      onRemove={() => {}}
    />,
  );
}

describe('FileDrop', () => {
  it('показывает ссылку на шаблон', () => {
    renderDrop('/api/tools/sks-scheme/templates/directory');
    const link = screen.getByRole('link', { name: /Скачать шаблон/ });
    expect(link).toHaveAttribute('href', '/api/tools/sks-scheme/templates/directory');
  });

  it('без шаблона ссылки нет', () => {
    renderDrop();
    expect(screen.queryByText('Скачать шаблон')).not.toBeInTheDocument();
  });

  it('у необязательного входа — пометка в заголовке', () => {
    renderDrop(undefined, { ...input, optional: true });
    expect(screen.getByText('Справочник шкафов (необязательно)')).toBeInTheDocument();
  });
});
