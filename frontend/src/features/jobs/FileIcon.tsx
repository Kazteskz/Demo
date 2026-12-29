/** Значок файла по его типу: PDF, чертёж или таблица. */
import { FileExcelOutlined, FileImageOutlined, FilePdfOutlined } from '@ant-design/icons';
import { isDrawing, isPdf } from './preview/previewKind';

/** Цвет — как принято у этих форматов: PDF красный, таблица зелёная, чертёж — акцентный. */
export function FileIcon({ name }: { name: string }) {
  const [Icon, color] = isPdf(name)
    ? [FilePdfOutlined, 'text-danger']
    : isDrawing(name)
      ? [FileImageOutlined, 'text-accent-text']
      : [FileExcelOutlined, 'text-success'];
  return (
    <span aria-hidden className={`shrink-0 text-lg leading-none ${color}`}>
      <Icon />
    </span>
  );
}
