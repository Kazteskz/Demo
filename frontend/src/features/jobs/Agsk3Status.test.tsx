/** Тесты строки АГСК-3: нового выпуска нет, новый есть и скачивается, сайт недоступен. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { api } from '@/shared/api/client';
import type { AgskStatus } from '@/shared/api/types';
import { Agsk3Status } from './Agsk3Status';

vi.mock('@/shared/api/client', async (original) => ({
  ...(await original<typeof import('@/shared/api/client')>()),
  api: { GET: vi.fn(), POST: vi.fn() },
}));

const status: AgskStatus = {
  released: '2026-10-29',
  codes_released: '2026-09-07',
  groups: 1067,
  latest: '2026-10-29',
  update_available: false,
  updating: false,
  checked_at: '2026-12-29T05:00:00Z',
  error: null,
  source_url: 'https://sana2015.kz/agsk3/',
};

/** Ответ клиента API с данными. */
function reply(data: AgskStatus) {
  return { data, response: new Response() } as never;
}

function renderStatus(first: AgskStatus) {
  vi.mocked(api.GET).mockResolvedValue(reply(first));
  render(
    <QueryClientProvider client={new QueryClient()}>
      <Agsk3Status />
    </QueryClientProvider>,
  );
}

describe('Agsk3Status', () => {
  beforeEach(() => vi.clearAllMocks());

  it('нового выпуска нет — только проверка', async () => {
    renderStatus(status);
    expect(await screen.findByText(/выпуск на 29\.10\.2026, новее на сайте нет/)).toBeVisible();
    expect(screen.getByText(/полные коды — из выпуска на 07\.09\.2026/)).toBeVisible();
    fireEvent.click(await screen.findByRole('button', { name: /Проверить обновление/ }));
    await vi.waitFor(() =>
      expect(api.GET).toHaveBeenLastCalledWith('/api/agsk3', {
        params: { query: { refresh: true } },
      }),
    );
  });

  it('новый выпуск — сообщение и загрузка по кнопке', async () => {
    const fresh = { ...status, latest: '2027-01-15', update_available: true };
    renderStatus(fresh);
    expect(await screen.findByText('Вышел новый выпуск АГСК-3: на 15.01.2027')).toBeVisible();
    vi.mocked(api.POST).mockResolvedValue(reply({ ...fresh, updating: true }));
    fireEvent.click(screen.getByRole('button', { name: /Скачать и обновить/ }));
    expect(await screen.findByText(/Скачиваем новый выпуск/)).toBeVisible();
  });

  it('сайт недоступен — причина и повторная проверка', async () => {
    renderStatus({ ...status, latest: null, error: 'Не удалось связаться с сайтом' });
    expect(await screen.findByText('Не удалось связаться с сайтом')).toBeVisible();
    expect(screen.queryByText(/новее на сайте нет/)).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Проверить обновление/ })).toBeEnabled();
  });
});
