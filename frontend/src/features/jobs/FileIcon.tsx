/** Значок файла по его типу: PDF, чертёж или таблица. */
import { FileExcelOutlined, FileImageOutlined, FilePdfOutlined } from '@ant-design/icons';
import { isDrawing, isPdf } from './preview/previewKind';

/** Цвет — как принято у этих форматов: PDF красный, таблица зелёная, чертёж синий. */
export function FileIcon({ name }: { name: string }) {
  if (isPdf(name)) return <FilePdfOutlined className="!text-red-600 dark:!text-red-400" />;
  if (isDrawing(name)) return <FileImageOutlined className="!text-blue-600 dark:!text-blue-400" />;
  return <FileExcelOutlined className="!text-green-600 dark:!text-green-500" />;
}
