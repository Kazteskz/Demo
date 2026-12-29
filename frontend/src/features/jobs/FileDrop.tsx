/** Поле загрузки входного файла инструмента (перетаскивание или выбор); у входа multiple — нескольких;
 * у входа с шаблоном — ссылка на шаблон. */
import { DownloadOutlined, InboxOutlined } from '@ant-design/icons';
import { Button, Tag, Typography, Upload } from 'antd';
import type { ToolInput } from '@/shared/api/types';
import { FileIcon } from './FileIcon';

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
 * (одним списком на каждый выбор). У входа multiple или optional под полем — выбранные файлы, каждый
 * можно убрать. У необязательного входа к названию добавляется «(необязательно)».
 * Под полем — «Скачать шаблон», если передан templateHref.
 */
export function FileDrop({ input, files, disabled, templateHref, onSelect, onRemove }: Props) {
  const single = !input.multiple ? files[0] : undefined;
  const title = input.optional ? `${input.title} (необязательно)` : input.title;
  const hint = input.multiple
    ? files.length
      ? `Выбрано файлов: ${files.length}. Перетащите ещё, чтобы добавить`
      : input.description
    : single
      ? `${input.title}: перетащите другой файл, чтобы заменить`
      : input.description;

  return (
    <div className="flex flex-col gap-3">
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
        <p className="ant-upload-drag-icon">
          {single ? <FileIcon name={single.name} /> : <InboxOutlined />}
        </p>
        <Typography.Text strong className="block">
          {single ? single.name : title}
        </Typography.Text>
        <Typography.Text type="secondary" className="block px-6 text-sm">
          {hint}
        </Typography.Text>
      </Upload.Dragger>
      {templateHref && (
        <div>
          <Button
            type="link"
            icon={<DownloadOutlined />}
            href={templateHref}
            download
            className="!px-0"
          >
            Скачать шаблон
          </Button>
        </div>
      )}
      {(input.multiple || input.optional) && files.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {files.map((file) => (
            <Tag
              key={file.name}
              icon={<FileIcon name={file.name} />}
              closable={!disabled}
              onClose={() => onRemove(file.name)}
              className="!m-0"
            >
              {file.name}
            </Tag>
          ))}
        </div>
      )}
    </div>
  );
}
