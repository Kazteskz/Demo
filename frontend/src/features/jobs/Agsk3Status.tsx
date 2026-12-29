/** Строка под полем АГСК-3: какой выпуск в программе, вышел ли новый, кнопка обновления. */
import { CloudDownloadOutlined, ReloadOutlined } from '@ant-design/icons';
import { Alert, Button, Typography } from 'antd';
import { useAgsk3 } from './useAgsk3';

/** «2026-10-29» → «29.10.2026». */
function formatDate(iso: string): string {
  return iso.split('-').reverse().join('.');
}

/** Новый выпуск — жёлтое сообщение с кнопкой «Скачать и обновить»; нового нет — «Проверить обновление». */
export function Agsk3Status() {
  const { status, checking, updating, error, refresh, update } = useAgsk3();
  const problem = error?.message ?? status?.error;
  const fresh = status?.update_available && status.latest ? formatDate(status.latest) : null;

  return (
    <div className="flex flex-col gap-2">
      {status && (
        <Typography.Text type="secondary" className="text-sm">
          В программе — выпуск на {formatDate(status.released)}
          {!fresh && !problem && status.latest && ', новее на сайте нет'}.{' '}
          {status.codes_released !== status.released &&
            `Он краткий, полные коды — из выпуска на ${formatDate(status.codes_released)}. `}
          <a href={status.source_url} target="_blank" rel="noreferrer">
            Сайт с выпусками
          </a>
        </Typography.Text>
      )}
      {problem && !updating && <Alert type="warning" showIcon title={problem} />}
      {fresh && !updating && (
        <Alert type="warning" showIcon title={`Вышел новый выпуск АГСК-3: на ${fresh}`} />
      )}
      {updating && (
        <Typography.Text className="text-sm">
          Скачиваем новый выпуск. Большой файл — это несколько минут, страницу можно закрыть.
        </Typography.Text>
      )}
      <div>
        {fresh || updating ? (
          <Button
            type="primary"
            icon={<CloudDownloadOutlined />}
            loading={updating}
            disabled={checking}
            onClick={update}
          >
            Скачать и обновить
          </Button>
        ) : (
          <Button icon={<ReloadOutlined />} loading={checking} onClick={refresh}>
            Проверить обновление
          </Button>
        )}
      </div>
    </div>
  );
}
