/** Какие готовые файлы можно посмотреть в приложении — по расширению. */

/** PDF показывает сам браузер. */
export function isPdf(filename: string): boolean {
  return /\.pdf$/i.test(filename);
}

/** Есть ли просмотр у файла: PDF, Excel, CSV. У чертежей DXF — нет. */
export function canPreview(filename: string): boolean {
  return isPdf(filename) || /\.(xlsx|csv)$/i.test(filename);
}
