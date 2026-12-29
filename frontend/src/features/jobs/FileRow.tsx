/** Строка файла: значок, имя, размер и кнопка «Убрать». */
import { DeleteOutlined } from '@ant-design/icons';
import { Button } from 'antd';
import { formatSize } from '@/shared/lib/formatSize';
import { FileIcon } from './FileIcon';

interface Props {
  name: string;
  /** Байт; у загруженных на сервер файлов размер неизвестен. */
  size?: number;
  disabled?: boolean;
  /** Не задано — кнопки нет. */
  onRemove?: () => void;
}

/** Длинное имя переносится, а не обрезается: в конце имени — редакция и дата. */
export function FileRow({ name, size, disabled, onRemove }: Props) {
  return (
    <div className="flex min-h-8 items-center gap-2.5">
      <FileIcon name={name} />
      <span className="min-w-0 flex-1 leading-snug break-words">{name}</span>
      {size !== undefined && (
        <span className="shrink-0 text-xs text-muted tabular-nums">{formatSize(size)}</span>
      )}
      {onRemove && (
        <Button
          type="text"
          size="small"
          icon={<DeleteOutlined />}
          disabled={disabled}
          aria-label={`Убрать «${name}»`}
          onClick={onRemove}
        />
      )}
    </div>
  );
}
