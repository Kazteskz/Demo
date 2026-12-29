/** Окно просмотра готового файла почти на весь экран; таблицу можно править, если инструмент это разрешает. */
import { DownloadOutlined, EditOutlined } from '@ant-design/icons';
import { Alert, App, Button, Modal } from 'antd';
import { downloadUrl } from '../api';
import { EditFooter } from './EditFooter';
import { PreviewContent } from './PreviewContent';
import { useTableEdits } from './useTableEdits';

interface Props {
  jobId: string;
  filename: string;
  /** Показать «Редактировать». */
  editable?: boolean;
  onClose: () => void;
}

/** Рисуется, только пока окно открыто: содержимое загружается при открытии. С несохранёнными правками
 * закрывается после подтверждения. */
export function PreviewModal({ jobId, filename, editable, onClose }: Props) {
  const table = useTableEdits(jobId, filename);
  const { modal } = App.useApp();
  // После первого сохранения здесь открыта копия: её можно править дальше, хотя сам результат уже нельзя
  const canEdit = editable || table.current !== filename;

  /** Закрывает окно или сначала спрашивает о правках. */
  function close() {
    if (table.saving) return;
    if (table.count === 0) return onClose();
    void modal.confirm({
      title: 'Закрыть без сохранения?',
      content: `Несохранённых правок: ${table.count}. Они пропадут.`,
      okText: 'Закрыть',
      cancelText: 'Продолжить правку',
      onOk: onClose,
    });
  }

  return (
    <Modal
      open
      onCancel={close}
      keyboard={!table.editing} // в режиме правки Esc отменяет ввод в ячейке
      mask={{ closable: !table.editing }}
      centered
      width="96vw"
      title={<span className="pr-8 break-all">{table.current}</span>}
      footer={
        table.editing ? (
          <EditFooter table={table} />
        ) : (
          <>
            {canEdit && (
              <Button icon={<EditOutlined />} onClick={table.start}>
                Редактировать
              </Button>
            )}
            <Button
              type="primary"
              icon={<DownloadOutlined />}
              href={downloadUrl(jobId, table.current)}
              download={table.current}
            >
              Скачать
            </Button>
          </>
        )
      }
    >
      <div className="flex h-[calc(100vh-170px)] flex-col gap-3">
        {table.error && <Alert type="error" showIcon title={table.error.message} />}
        <div className="min-h-0 flex-1">
          <PreviewContent jobId={jobId} table={table} />
        </div>
      </div>
    </Modal>
  );
}
