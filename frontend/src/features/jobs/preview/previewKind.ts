/** Какие готовые файлы можно посмотреть в приложении — по расширению. */

/** PDF показывает сам браузер. */
export function isPdf(filename: string): boolean {
  return /\.pdf$/i.test(filename);
}

/** Чертёж DXF сервер переводит в картинку. */
export function isDrawing(filename: string): boolean {
  return /\.(dxf|emp)$/i.test(filename);
}

/** Есть ли просмотр у файла: PDF, DXF, Excel, CSV — всё, что выдают инструменты. */
export function canPreview(filename: string): boolean {
  return isPdf(filename) || isDrawing(filename) || /\.(xlsx|csv)$/i.test(filename);
}
