/** Готовый файл задания: кнопка скачивания и «глаз» — просмотр без скачивания. */
import { DownloadOutlined, EyeOutlined } from '@ant-design/icons';
import { Button, Space, Tooltip } from 'antd';
import { useState } from 'react';
import { downloadUrl } from './api';
import { canPreview } from './preview/previewKind';
import { PreviewModal } from './preview/PreviewModal';

/** «Глаз» — только у файлов, которые приложение умеет показать (canPreview). */
export function OutputFile({ jobId, name }: { jobId: string; name: string }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <Space.Compact size="large">
        <Button
          type="primary"
          icon={<DownloadOutlined />}
          href={downloadUrl(jobId, name)}
          download={name}
        >
          {name}
        </Button>
        {canPreview(name) && (
          <Tooltip title="Посмотреть">
            <Button
              icon={<EyeOutlined />}
              aria-label={`Посмотреть «${name}»`}
              onClick={() => setOpen(true)}
            />
          </Tooltip>
        )}
      </Space.Compact>
      {canPreview(name) && (
        <PreviewModal jobId={jobId} filename={name} open={open} onClose={() => setOpen(false)} />
      )}
    </>
  );
}
