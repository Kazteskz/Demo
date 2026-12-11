/** Тесты сценария инструмента: автозапуск проверки, шаги и сброс устаревших ошибок. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, renderHook, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { Job, ToolInfo } from '@/shared/api/types';
import * as api from './api';
import { useJobFlow } from './useJobFlow';

vi.mock('./api');

const tool: ToolInfo = {
  id: 'kj-compare',
  title: 'Проверка КЖ',
  description: '',
  inputs: [
    { key: 'old', title: 'Старый КЖ', description: '', accept: ['.xlsx'], sheet_select: true },
    { key: 'new', title: 'Новый КЖ', description: '', accept: ['.xlsx'], sheet_select: true },
  ],
};

/** Задание с заданным статусом. */
function job(status: Job['status'], outputs: string[] = []): Job {
  return { id: 'j1', tool_id: tool.id, status, created_at: '', inputs: {}, issues: [], outputs };
}

/** Хук внутри свежего QueryClient (без повторов запросов). */
function renderFlow() {
  const client = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  const wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
  return renderHook(() => useJobFlow(tool), { wrapper });
}

const file = (name: string) => new File(['x'], name);

describe('useJobFlow', () => {
  beforeEach(() => vi.resetAllMocks());

  it('отправляет на проверку, только когда выбраны все файлы', async () => {
    vi.mocked(api.createJob).mockResolvedValue(job('ready'));
    const { result } = renderFlow();

    act(() => result.current.selectFile('old', file('old.xlsx')));
    expect(api.createJob).not.toHaveBeenCalled();
    expect(result.current.step).toBe('upload');

    act(() => result.current.selectFile('new', file('new.xlsx')));
    await waitFor(() => expect(result.current.step).toBe('check'));
    expect(api.createJob).toHaveBeenCalledTimes(1);
  });

  it('ошибка прошлого действия пропадает после успешного следующего', async () => {
    vi.mocked(api.createJob).mockResolvedValue(job('ready'));
    vi.mocked(api.selectSheets).mockRejectedValue(new Error('Нет такого листа'));
    vi.mocked(api.runJob).mockResolvedValue(job('done', ['out.xlsx']));
    const { result } = renderFlow();

    act(() => result.current.selectFile('old', file('old.xlsx')));
    act(() => result.current.selectFile('new', file('new.xlsx')));
    await waitFor(() => expect(result.current.step).toBe('check'));

    act(() => result.current.selectSheet('old', 'Лист2'));
    await waitFor(() => expect(result.current.error?.message).toBe('Нет такого листа'));

    act(() => result.current.start());
    await waitFor(() => expect(result.current.step).toBe('result'));
    expect(result.current.error).toBeNull();
  });
});
