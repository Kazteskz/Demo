/** Состояние интерфейса, которое запоминается в браузере (свёрнутая панель, закрытые группы). */
import { useState } from 'react';

/** Сохранённое значение; его нет, оно испорчено или другого типа — fallback. */
function read<T>(key: string, fallback: T): T {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(key) ?? 'null');
    const same =
      typeof saved === typeof fallback && Array.isArray(saved) === Array.isArray(fallback);
    return saved !== null && same ? (saved as T) : fallback;
  } catch {
    return fallback;
  }
}

/** Как useState, но значение хранится в localStorage под ключом key; хранилище закрыто — живёт до перезагрузки. */
export function useStoredState<T>(key: string, fallback: T) {
  const [value, setValue] = useState(() => read(key, fallback));
  /** Меняет и запоминает значение. */
  function save(next: T) {
    setValue(next);
    try {
      localStorage.setItem(key, JSON.stringify(next));
    } catch {
      // Хранилище заполнено или закрыто: на работу страницы это не влияет
    }
  }
  return [value, save] as const;
}
