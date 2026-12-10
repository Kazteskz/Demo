/** Итог выполненного задания: кнопки скачивания готовых файлов. */
import { DownloadOutlined } from '@ant-design/icons';
import { Button, Result } from 'antd';
import type { Job } from '@/shared/api/types';
import { downloadUrl } from './api';

/** Экран «готово» со ссылкой на каждый файл результата и кнопкой новой обработки. */
export function JobResult({ job, onReset }: { job: Job; onReset: () => void }) {
  return (
    <Result
      status="success"
      title="Готово"
      subTitle={
        job.outputs.length === 1 ? 'Файл результата сформирован.' : 'Файлы результата сформированы.'
      }
      extra={
        <div className="flex flex-col items-center gap-3">
          {job.outputs.map((name) => (
            <Button
              key={name}
              type="primary"
              size="large"
              icon={<DownloadOutlined />}
              href={downloadUrl(job.id, name)}
              download={name}
            >
              {name}
            </Button>
          ))}
          <Button type="link" onClick={onReset}>
            Обработать другой файл
          </Button>
        </div>
      }
    />
  );
}
