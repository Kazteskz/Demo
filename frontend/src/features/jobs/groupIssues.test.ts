/** Тесты объединения одинаковых проблем и записи номеров строк. */
import { describe, expect, it } from 'vitest';
import type { Issue } from '@/shared/api/types';
import { formatRows, groupIssues } from './groupIssues';

/** Ошибка кириллицы в заданной строке и столбце. */
function cyrillic(row: number, column = 'Откуда', message = '«=Е08+U1»'): Issue {
  return { severity: 'error', code: 'endpoint.cyrillic', message, sheet: 'Лист', row, column };
}

describe('groupIssues', () => {
  it('объединяет одинаковые сообщения и собирает строки и столбцы', () => {
    const groups = groupIssues([
      cyrillic(9),
      cyrillic(5, 'Куда'),
      cyrillic(7, 'Откуда', '«=Е10+U1»'),
      cyrillic(5),
    ]);
    expect(groups).toHaveLength(2);
    expect(groups[0]).toMatchObject({ rows: [5, 9], columns: ['Откуда', 'Куда'] });
    expect(groups[1]).toMatchObject({ rows: [7] });
  });

  it('не объединяет ошибку и предупреждение с одним текстом', () => {
    const warning: Issue = { ...cyrillic(5), severity: 'warning' };
    expect(groupIssues([cyrillic(5), warning])).toHaveLength(2);
  });
});

describe('formatRows', () => {
  it('сжимает подряд идущие строки в диапазоны', () => {
    expect(formatRows([5, 6, 7, 10, 12, 13])).toBe('5–7, 10, 12–13');
    expect(formatRows([])).toBe('');
  });
});

describe('groupIssues по файлам', () => {
  it('одинаковые сообщения из разных файлов не объединяются', () => {
    const groups = groupIssues([
      { ...cyrillic(5), file: 'Старый КЖ' },
      { ...cyrillic(5), file: 'Новый КЖ' },
    ]);
    expect(groups.map((g) => g.file)).toEqual(['Старый КЖ', 'Новый КЖ']);
  });
});
