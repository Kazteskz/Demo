/** Поле загрузки входного файла инструмента (перетаскивание или выбор); у входа multiple — нескольких;
 * у входа с шаблоном — ссылка на шаблон. */
import { DownloadOutlined, UploadOutlined } from '@ant-design/icons';
import { Upload } from 'antd';
import type { ToolInput } from '@/shared/api/types';
import { FileRow } from './FileRow';

interface Props {
  input: ToolInput;
  files: File[];
  disabled: boolean;
  /** Адрес шаблона этого входа; не задан — ссылки нет. */
  templateHref?: string;
  onSelect: (files: File[]) => void;
  onRemove: (name: string) => void;
}

/**
 * Принимает файлы с расширением из input.accept; они не отправляются сами — их забирает onSelect
 * (одним списком на каждый выбор). Выбранные файлы — строками над полем, каждый можно убрать; новый файл
 * заменяет прежний, а у входа multiple — добавляется. У необязательного входа к названию добавляется
 * «(необязательно)». «Скачать шаблон» — если передан templateHref.
 */
export function FileDrop({ input, files, disabled, templateHref, onSelect, onRemove }: Props) {
  const title = input.optional ? `${input.title} (необязательно)` : input.title;
  const action = !files.length
    ? input.multiple
      ? 'Выберите файлы или перетащите их сюда'
      : 'Выберите файл или перетащите его сюда'
    : input.multiple
      ? 'Добавить файлы'
      : 'Заменить файл';

  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex items-baseline justify-between gap-3">
        <span className="font-medium">{title}</span>
        {templateHref && (
          <a href={templateHref} download className="shrink-0 text-xs text-accent-text">
            <DownloadOutlined /> Скачать шаблон
          </a>
        )}
      </div>
      {files.map((file) => (
        <FileRow
          key={file.name}
          name={file.name}
          size={file.size}
          disabled={disabled}
          onRemove={() => onRemove(file.name)}
        />
      ))}
      <Upload.Dragger
        accept={input.accept.join(',')}
        multiple={input.multiple}
        showUploadList={false}
        disabled={disabled}
        beforeUpload={(file, batch) => {
          // beforeUpload вызывается для каждого файла пачки: отдаём пачку один раз, на последнем
          if (file === batch[batch.length - 1]) onSelect(batch);
          return false;
        }}
      >
        <span className={`flex items-center justify-center gap-2 ${files.length ? '' : 'py-2'}`}>
          <span aria-hidden className="text-accent-text">
            <UploadOutlined />
          </span>
          {action}
          <span className="text-xs text-muted">{input.accept.join(', ')}</span>
        </span>
      </Upload.Dragger>
      {input.description && <p className="m-0 text-xs text-muted">{input.description}</p>}
    </div>
  );
}
