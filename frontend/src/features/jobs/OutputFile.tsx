/** Готовый файл задания строкой: значок, имя, просмотр (и правка таблицы) без скачивания, скачивание. */
import { DownloadOutlined, EyeOutlined } from '@ant-design/icons';
import { Button } from 'antd';
import { useState } from 'react';
import { downloadUrl } from './api';
import { FileIcon } from './FileIcon';
import { canPreview } from './preview/previewKind';
import { PreviewModal } from './preview/PreviewModal';

interface Props {
  jobId: string;
  name: string;
  /** «Скачать» — главное действие экрана (файл один). */
  primary?: boolean;
  /** Таблицу можно править в окне просмотра. */
  editable?: boolean;
}

/** «Посмотреть» — только у файлов, которые приложение умеет показать (canPreview). */
export function OutputFile({ jobId, name, primary, editable }: Props) {
  const [open, setOpen] = useState(false);
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-2 px-4 py-2.5">
      <FileIcon name={name} />
      <span className="min-w-48 flex-1 font-medium break-words">{name}</span>
      <div className="flex gap-2">
        {canPreview(name) && (
          <Button
            icon={<EyeOutlined />}
            aria-label={`Посмотреть «${name}»`}
            onClick={() => setOpen(true)}
          >
            Посмотреть
          </Button>
        )}
        <Button
          type={primary ? 'primary' : 'default'}
          icon={<DownloadOutlined />}
          href={downloadUrl(jobId, name)}
          download={name}
          aria-label={`Скачать «${name}»`}
        >
          Скачать
        </Button>
      </div>
      {open && (
        <PreviewModal
          jobId={jobId}
          filename={name}
          editable={editable}
          onClose={() => setOpen(false)}
        />
      )}
    </div>
  );
}
