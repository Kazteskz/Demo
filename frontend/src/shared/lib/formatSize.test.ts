/** Проверка подписи размера файла. */
import { expect, test } from 'vitest';
import { formatSize } from './formatSize';

test.each([
  [0, '0 Б'],
  [1023, '1023 Б'],
  [1536, '1,5 КБ'],
  [250 * 1024, '250 КБ'],
  [5.25 * 1024 * 1024, '5,3 МБ'],
])('%d байт — %s', (bytes, text) => expect(formatSize(bytes)).toBe(text));
