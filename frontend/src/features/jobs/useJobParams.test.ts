/** Тесты значений параметров: когда готовый результат устарел. */
import { act, renderHook } from '@testing-library/react';
import { expect, it } from 'vitest';
import type { Job, ToolInfo } from '@/shared/api/types';
import { useJobParams } from './useJobParams';

it('пробелы по краям текста — не изменение: сервер их убирает', () => {
  const tool = { params: [{ key: 'code', required: true }] } as unknown as ToolInfo;
  const job = { status: 'done', defaults: {}, params: { code: 'СС-1' } } as unknown as Job;
  const { result } = renderHook(() => useJobParams(tool, job));
  act(() => result.current.setValue('code', ' СС-1 '));
  expect(result.current.changedSince(job)).toBe(false);
  act(() => result.current.setValue('code', 'СС-2'));
  expect(result.current.changedSince(job)).toBe(true);
});
