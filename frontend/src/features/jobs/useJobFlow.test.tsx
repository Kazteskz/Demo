/** Тесты сценария инструмента: автозапуск проверки, несколько файлов, параметры, шаги и сброс ошибок. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { act, renderHook, waitFor } from '@testing-library/react';
import type { ReactNode } from 'react';
import { MemoryRouter, parsePath } from 'react-router';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { Job, ToolInfo } from '@/shared/api/types';
import * as api from './api';
import { passFile } from './nextFile';
import { useJobFlow } from './useJobFlow';

vi.mock('./api');

const input = {
  description: '',
  accept: ['.xlsx'],
  sheet_select: true,
  multiple: false,
  optional: false,
  from_chain: false,
};
const tool: ToolInfo = {
  id: 'kj-compare',
  title: 'Проверка КЖ',
  summary: '',
  icon: 'compare',
  description: '',
  section: 'kj',
  editable: false,
  inputs: [
    { ...input, key: 'old', title: 'Старый КЖ' },
    { ...input, key: 'new', title: 'Новый КЖ' },
  ],
  params: [],
};
const param = {
  description: '',
  type: 'number' as const,
  options: [],
  multiline: false,
  required: true,
  step: 1,
  unit: '',
};
const estimateTool: ToolInfo = {
  id: 'cost-breakdown',
  title: 'Раскладка затрат',
  summary: '',
  icon: 'calculator',
  description: '',
  section: 'estimate',
  editable: false,
  inputs: [{ ...input, key: 'estimates', title: 'Сметы', sheet_select: false, multiple: true }],
  params: [
    { ...param, key: 'site_overhead', title: 'ОПЗ', step: 0.1, unit: '%' },
    { ...param, key: 'vat', title: 'НДС', default: 16, unit: '%' },
  ],
};

const bookTool: ToolInfo = {
  ...tool,
  id: 'survey-book',
  section: 'survey',
  inputs: [
    { ...input, key: 'pdf', title: 'PDF', sheet_select: false },
    { ...input, key: 'en100', title: 'Справочник', sheet_select: false, optional: true },
  ],
};

/** Задание с заданным статусом. */
function job(
  status: Job['status'],
  outputs: string[] = [],
  params: Job['params'] = {},
  tool_id = tool.id,
): Job {
  return {
    id: 'j1',
    tool_id,
    status,
    created_at: '',
    inputs: {},
    issues: [],
    outputs,
    params,
    run_issues: [],
    edited: {},
    defaults: {},
    options: {},
    notes: [],
    stale: false,
  };
}

/** Задание «Раскладки затрат». */
const estimateJob = (status: Job['status'], params: Job['params'] = {}) =>
  job(status, [], params, estimateTool.id);

/** Хук внутри свежего QueryClient (без повторов запросов) на странице с адресом address. */
function renderFlow(current: ToolInfo = tool, address = '/', state?: unknown) {
  const client = new QueryClient({
    defaultOptions: { mutations: { retry: false }, queries: { retry: false } },
  });
  const wrapper = ({ children }: { children: ReactNode }) => (
    <MemoryRouter initialEntries={[{ ...parsePath(address), state }]}>
      <QueryClientProvider client={client}>{children}</QueryClientProvider>
    </MemoryRouter>
  );
  return renderHook(() => useJobFlow(current), { wrapper });
}

const file = (name: string) => new File(['x'], name);

describe('useJobFlow', () => {
  beforeEach(() => {
    vi.resetAllMocks();
    localStorage.clear();
  });

  it('отправляет на проверку, только когда выбраны все файлы', async () => {
    vi.mocked(api.createJob).mockResolvedValue(job('ready'));
    const { result } = renderFlow();

    act(() => result.current.selectFiles('old', [file('old.xlsx')]));
    expect(api.createJob).not.toHaveBeenCalled();
    expect(result.current.step).toBe('upload');

    act(() => result.current.selectFiles('new', [file('new.xlsx')]));
    await waitFor(() => expect(result.current.step).toBe('check'));
    expect(api.createJob).toHaveBeenCalledTimes(1);
  });

  it('необязательный вход: проверка по кнопке и без него', async () => {
    vi.mocked(api.createJob).mockResolvedValue(job('ready', [], {}, bookTool.id));
    const { result } = renderFlow(bookTool);
    expect(result.current.manualCheck).toBe(true);
    expect(result.current.canCheck).toBe(false);

    act(() => result.current.selectFiles('pdf', [file('sas.pdf')]));
    expect(api.createJob).not.toHaveBeenCalled(); // ждём, вдруг добавят справочник
    expect(result.current.canCheck).toBe(true);

    act(() => result.current.check());
    await waitFor(() => expect(result.current.step).toBe('check'));
    expect(vi.mocked(api.createJob).mock.calls[0]?.[1].en100).toBeUndefined();
  });

  it('файл, переданный «Дальше», уже выбран; проверка — по кнопке', async () => {
    vi.mocked(api.createJob).mockResolvedValue(job('ready'));
    const single = { ...tool, inputs: [tool.inputs[0]!] };
    const { result } = renderFlow(single, '/', passFile('old', file('правка.xlsx')));
    expect(result.current.files.old?.[0]?.name).toBe('правка.xlsx');
    expect(result.current.manualCheck).toBe(true);
    expect(api.createJob).not.toHaveBeenCalled();

    act(() => result.current.check());
    await waitFor(() => expect(result.current.step).toBe('check'));
  });

  it('ошибка прошлого действия пропадает после успешного следующего', async () => {
    vi.mocked(api.createJob).mockResolvedValue(job('ready'));
    vi.mocked(api.selectSheets).mockRejectedValue(new Error('Нет такого листа'));
    vi.mocked(api.runJob).mockResolvedValue(job('done', ['out.xlsx']));
    const { result } = renderFlow();

    act(() => result.current.selectFiles('old', [file('old.xlsx')]));
    act(() => result.current.selectFiles('new', [file('new.xlsx')]));
    await waitFor(() => expect(result.current.step).toBe('check'));

    act(() => result.current.selectSheet('old', 'Лист2'));
    await waitFor(() => expect(result.current.error?.message).toBe('Нет такого листа'));

    act(() => result.current.start());
    await waitFor(() => expect(result.current.step).toBe('result'));
    expect(result.current.error).toBeNull();
    expect(localStorage.getItem('recentJobs')).toContain('out.xlsx');
  });

  it('несколько файлов: добавляются пачками, проверка — по кнопке', async () => {
    vi.mocked(api.createJob).mockResolvedValue(estimateJob('ready'));
    const { result } = renderFlow(estimateTool);

    act(() => result.current.selectFiles('estimates', [file('a.xls'), file('b.xls')]));
    act(() => result.current.selectFiles('estimates', [file('b.xls'), file('c.xls')]));
    act(() => result.current.removeFile('estimates', 'a.xls'));
    expect(api.createJob).not.toHaveBeenCalled();
    expect(result.current.files.estimates?.map((f) => f.name)).toEqual(['b.xls', 'c.xls']);

    act(() => result.current.check());
    await waitFor(() => expect(result.current.step).toBe('check'));
    expect(vi.mocked(api.createJob).mock.calls[0]?.[1].estimates).toHaveLength(2);
  });

  it('подобранное по файлу значение попадает в форму и меняется вместе с листом', async () => {
    vi.mocked(api.createJob).mockResolvedValue({
      ...estimateJob('ready'),
      defaults: { vat: 12 },
    });
    vi.mocked(api.selectSheets).mockResolvedValue({
      ...estimateJob('ready'),
      defaults: { vat: 10 },
    });
    const { result } = renderFlow(estimateTool);
    act(() => result.current.selectFiles('estimates', [file('a.xls')]));
    act(() => result.current.check());
    await waitFor(() => expect(result.current.params.values.vat).toBe(12));
    act(() => result.current.selectSheet('estimates', 'Лист2'));
    await waitFor(() => expect(result.current.params.values.vat).toBe(10));
  });

  it('запуск только с заполненными параметрами; пересчёт после изменения', async () => {
    vi.mocked(api.createJob).mockResolvedValue(estimateJob('ready'));
    vi.mocked(api.runJob).mockResolvedValue(estimateJob('done', { site_overhead: 8.4, vat: 16 }));
    const { result } = renderFlow(estimateTool);
    act(() => result.current.selectFiles('estimates', [file('a.xls')]));
    act(() => result.current.check());
    await waitFor(() => expect(result.current.step).toBe('check'));

    expect(result.current.params.complete).toBe(false);
    act(() => result.current.start());
    expect(api.runJob).not.toHaveBeenCalled();

    act(() => result.current.params.setValue('site_overhead', 8.4));
    act(() => result.current.start());
    await waitFor(() => expect(result.current.step).toBe('result'));
    expect(api.runJob).toHaveBeenCalledWith('j1', { site_overhead: 8.4, vat: 16 });
    expect(result.current.params.changedSince(result.current.job!)).toBe(false);

    act(() => result.current.params.setValue('site_overhead', 7.3));
    expect(result.current.params.changedSince(result.current.job!)).toBe(true);
  });

  it('задание из адреса открывается с результатом и своими параметрами', async () => {
    vi.mocked(api.getJob).mockResolvedValue(estimateJob('done', { site_overhead: 7, vat: 12 }));
    const { result } = renderFlow(estimateTool, '/?job=j1');
    expect(result.current.loading).toBe(true);
    await waitFor(() => expect(result.current.step).toBe('result'));
    expect(result.current.params.values).toEqual({ site_overhead: 7, vat: 12 });
    expect(localStorage.getItem('recentJobs')).toBeNull(); // чужая ссылка — не своё задание
    expect(result.current.params.changedSince(result.current.job!)).toBe(false);

    act(() => result.current.reset());
    await waitFor(() => expect(result.current.step).toBe('upload'));
  });

  it('задания нет или оно другого инструмента — сообщение и загрузка файлов', async () => {
    vi.mocked(api.getJob).mockRejectedValueOnce(new Error('Задание не найдено'));
    const missing = renderFlow(tool, '/?job=j1').result;
    await waitFor(() => expect(missing.current.error?.message).toBe('Задание не найдено'));

    vi.mocked(api.getJob).mockResolvedValue(estimateJob('done'));
    const foreign = renderFlow(tool, '/?job=j1').result;
    await waitFor(() => expect(foreign.current.error?.message).toMatch(/другого инструмента/));
    expect(foreign.current.step).toBe('upload');
  });
});
