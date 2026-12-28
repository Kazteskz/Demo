/** Проверка деления инструментов на строки по цепочкам. */
import { expect, test } from 'vitest';
import type { ToolInfo } from '@/shared/api/types';
import { toolRows } from './toolRows';

const tool = (id: string, chain: string | null) => ({ id, chain }) as ToolInfo;

test('у каждой цепочки своя строка, инструменты без цепочки — вместе', () => {
  const tools = [tool('a', 'x'), tool('b', 'x'), tool('c', 'y'), tool('d', null), tool('e', null)];
  expect(toolRows(tools).map((row) => row.map((t) => t.id))).toEqual([
    ['a', 'b'],
    ['c'],
    ['d', 'e'],
  ]);
  expect(toolRows([])).toEqual([]);
});
