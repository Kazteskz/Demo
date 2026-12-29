/** Готовый файл задания строкой: значок, имя, просмотр без скачивания и скачивание. */
import { DownloadOutlined, EyeOutlined } from '@ant-design/icons';
import { Button, Typography } from 'antd';
import { useState } from 'react';
import { downloadUrl } from './api';
import { FileIcon } from './FileIcon';
import { canPreview } from './preview/previewKind';
import { PreviewModal } from './preview/PreviewModal';

/** «Посмотреть» — только у файлов, которые приложение умеет показать (canPreview). */
export function OutputFile({ jobId, name }: { jobId: string; name: string }) {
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
      {canPreview(name) && (
        <PreviewModal jobId={jobId} filename={name} open={open} onClose={() => setOpen(false)} />
      )}
    </div>
  );
}
