/** Готовый файл задания строкой: значок, имя, просмотр (и правка таблицы) без скачивания, скачивание. */
import { DownloadOutlined, EyeOutlined } from '@ant-design/icons';
import { Button, Typography } from 'antd';
import { useState } from 'react';
import { downloadUrl } from './api';
import { FileIcon } from './FileIcon';
import { canPreview } from './preview/previewKind';
import { PreviewModal } from './preview/PreviewModal';

interface Props {
  jobId: string;
  name: string;
  /** Таблицу можно править в окне просмотра. */
  editable?: boolean;
}

/** «Посмотреть» — только у файлов, которые приложение умеет показать (canPreview). */
export function OutputFile({ jobId, name, editable }: Props) {
  const [open, setOpen] = useState(false);
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3">
      <span className="text-2xl">
        <FileIcon name={name} />
      </span>
      <Typography.Text strong className="min-w-48 flex-1 break-words">
        {name}
      </Typography.Text>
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
          type="primary"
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
