/** Тесты поля загрузки: ссылка на шаблон есть только у входа с шаблоном. */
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
};

function renderDrop(templateHref?: string) {
  render(
    <FileDrop
      input={input}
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
});
