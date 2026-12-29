/** Загрузка картинки (росписи) как значения параметра: предпросмотр, замена и удаление. */
import { DeleteOutlined, UploadOutlined } from '@ant-design/icons';
import { App, Button, Upload } from 'antd';

interface Props {
  label: string;
  value: string;
  onChange: (value: string) => void;
}

const MAX_MB = 5;

/** Файл как data URL — в таком виде картинка уходит на сервер вместе с остальными параметрами. */
function readAsDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result as string);
    reader.onerror = () => reject(new Error('Не удалось прочитать файл'));
    reader.readAsDataURL(file);
  });
}

/** value — data URL или пустая строка (не загружена). Файл никуда не отправляется до запуска. */
export function ImageInput({ label, value, onChange }: Props) {
  const { message } = App.useApp();

  /** Проверяет тип и размер и отдаёт картинку наверх; само поле Upload файл не отправляет. */
  async function select(file: File) {
    if (!['image/png', 'image/jpeg'].includes(file.type)) {
      message.error('Нужна картинка PNG или JPG');
    } else if (file.size > MAX_MB * 1024 * 1024) {
      message.error(`Картинка больше ${MAX_MB} МБ`);
    } else {
      await readAsDataUrl(file).then(onChange, (error: Error) => message.error(error.message));
    }
  }

  return (
    <div className="flex items-center gap-2">
      <Upload
        accept=".png,.jpg,.jpeg"
        showUploadList={false}
        beforeUpload={(file) => {
          void select(file);
          return Upload.LIST_IGNORE;
        }}
      >
        <Button icon={<UploadOutlined />} aria-label={label}>
          {value ? 'Заменить' : 'Загрузить'}
        </Button>
      </Upload>
      {value && (
        <>
          <img
            src={value}
            alt={label}
            className="h-8 max-w-24 rounded border border-gray-200 bg-white dark:border-slate-700 object-contain"
          />
          <Button
            type="text"
            icon={<DeleteOutlined />}
            aria-label={`Убрать: ${label}`}
            onClick={() => onChange('')}
          />
        </>
      )}
    </div>
  );
}
