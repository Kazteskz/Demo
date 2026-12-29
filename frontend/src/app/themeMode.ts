/** Выбор темы (светлая, тёмная, как в системе): хранится в браузере, применяется к <html>. */
import { useSyncExternalStore } from 'react';

export const THEME_MODES = ['system', 'light', 'dark'] as const;
export type ThemeMode = (typeof THEME_MODES)[number];

const STORAGE_KEY = 'theme'; // тот же ключ читает скрипт в index.html
const systemDark = window.matchMedia('(prefers-color-scheme: dark)');
const listeners = new Set<() => void>();

/** Сохранённый выбор; не выбрано или значение незнакомое — «как в системе». */
function getMode(): ThemeMode {
  const saved = localStorage.getItem(STORAGE_KEY);
  return THEME_MODES.find((mode) => mode === saved) ?? 'system';
}

/** Тёмная ли тема сейчас с учётом настройки системы. */
function getDark(): boolean {
  const mode = getMode();
  return mode === 'dark' || (mode === 'system' && systemDark.matches);
}

/** Отмечает тему на <html>: data-theme — для классов dark: Tailwind, data-ag-theme-mode — для AG Grid. */
function apply() {
  const theme = getDark() ? 'dark' : 'light';
  document.documentElement.dataset.theme = theme;
  document.documentElement.dataset.agThemeMode = theme;
  listeners.forEach((listener) => listener());
}

/** Запоминает выбор и сразу применяет его. */
export function setThemeMode(mode: ThemeMode) {
  localStorage.setItem(STORAGE_KEY, mode);
  apply();
}

function subscribe(listener: () => void) {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** Выбранный режим и итоговая тема; обновляются при выборе, смене темы системы и выборе в другой вкладке. */
export function useThemeMode() {
  return {
    mode: useSyncExternalStore(subscribe, getMode),
    dark: useSyncExternalStore(subscribe, getDark),
  };
}

systemDark.addEventListener('change', apply);
window.addEventListener('storage', apply);
apply();
