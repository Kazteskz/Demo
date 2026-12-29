/** Тесты выбора темы: применяется к странице и запоминается. */
import { fireEvent, render, screen } from '@testing-library/react';
import { expect, test } from 'vitest';
import { ThemeSwitch } from './ThemeSwitch';

test('по умолчанию — как в системе, выбранная тема применяется и запоминается', async () => {
  render(<ThemeSwitch />);
  expect(document.documentElement.dataset.theme).toBe('light');

  fireEvent.click(screen.getByRole('button', { name: 'Тема: Как в системе' }));
  fireEvent.click(await screen.findByText('Тёмная'));

  expect(document.documentElement.dataset.theme).toBe('dark');
  expect(localStorage.getItem('theme')).toBe('dark');
  expect(screen.getByRole('button', { name: 'Тема: Тёмная' })).toBeInTheDocument();
});
