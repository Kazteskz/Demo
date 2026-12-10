/** Типизированный клиент API (openapi-fetch по сгенерированной схеме) и разбор ошибок сервера. */
import createClient from 'openapi-fetch';
import type { paths } from './schema';

/** Клиент API: пути, параметры и ответы проверяются по схеме OpenAPI бэкенда. */
export const api = createClient<paths>({ baseUrl: '' });

/** Ошибка запроса с сообщением для пользователя и HTTP-кодом. */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

/** Ответ openapi-fetch: data при успехе, error при ошибке. */
interface FetchResult<T> {
  data?: T;
  error?: unknown;
  response: Response;
}

/** Данные ответа или ApiError с сообщением сервера (поле `message`), понятным пользователю. */
export function unwrap<T>({ data, error, response }: FetchResult<T>): T {
  if (error !== undefined || data === undefined) {
    const message =
      typeof error === 'object' && error !== null && 'message' in error
        ? String(error.message)
        : `Ошибка сервера (${response.status})`;
    throw new ApiError(message, response.status);
  }
  return data;
}
