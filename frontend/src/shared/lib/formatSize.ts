/** Размер файла для пользователя. */

const KB = 1024;
const MB = KB * 1024;

/** 1536 → «1,5 КБ»; до килобайта — в байтах, от 100 — без дробной части. */
export function formatSize(bytes: number): string {
  if (bytes < KB) return `${bytes} Б`;
  const [value, unit] = bytes < MB ? [bytes / KB, 'КБ'] : [bytes / MB, 'МБ'];
  return `${value.toLocaleString('ru-RU', { maximumFractionDigits: value < 100 ? 1 : 0 })} ${unit}`;
}
