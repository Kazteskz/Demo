/** Окно просмотра готового файла почти на весь экран: PDF средствами браузера, DXF — чертежом, Excel и CSV — таблицей. */
import { DownloadOutlined } from '@ant-design/icons';
import { Button, Modal } from 'antd';
import { downloadUrl, drawingUrl, inlineUrl } from '../api';
import { DrawingView } from './DrawingView';
import { isDrawing, isPdf } from './previewKind';
import { WorkbookView } from './WorkbookView';

interface Props {
  jobId: string;
  filename: string;
  open: boolean;
  onClose: () => void;
}

/** Только чтение; содержимое загружается при открытии и убирается при закрытии. */
export function PreviewModal({ jobId, filename, open, onClose }: Props) {
  return (
    <Modal
      open={open}
      onCancel={onClose}
      destroyOnHidden
      centered
      width="96vw"
      title={<span className="pr-8 break-all">{filename}</span>}
      footer={
        <Button
          type="primary"
          icon={<DownloadOutlined />}
          href={downloadUrl(jobId, filename)}
          download={filename}
        >
          Скачать
        </Button>
      }
    >
      <div className="h-[calc(100vh-170px)]">
        {isPdf(filename) ? (
          <iframe
            className="h-full w-full border-0"
            src={inlineUrl(jobId, filename)}
            title={filename}
          />
        ) : isDrawing(filename) ? (
          <DrawingView src={drawingUrl(jobId, filename)} name={filename} />
        ) : (
          <WorkbookView jobId={jobId} filename={filename} />
        )}
      </div>
    </Modal>
  );
}
