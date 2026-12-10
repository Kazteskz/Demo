/** Поле загрузки одного входного файла инструмента (перетаскивание или выбор). */
import { FileExcelOutlined, InboxOutlined } from '@ant-design/icons';
import { Upload, Typography } from 'antd';
import type { ToolInput } from '@/shared/api/types';

interface Props {
  input: ToolInput;
  file: File | undefined;
  disabled: boolean;
  onSelect: (file: File) => void;
}

/** Принимает один файл с расширением из input.accept; файл не отправляется сам — его забирает onSelect. */
export function FileDrop({ input, file, disabled, onSelect }: Props) {
  return (
    <Upload.Dragger
      accept={input.accept.join(',')}
      multiple={false}
      showUploadList={false}
      disabled={disabled}
      beforeUpload={(selected) => {
        onSelect(selected);
        return false;
      }}
    >
      <p className="ant-upload-drag-icon">{file ? <FileExcelOutlined /> : <InboxOutlined />}</p>
      <Typography.Text strong className="block">
        {file ? file.name : input.title}
      </Typography.Text>
      <Typography.Text type="secondary" className="block px-6 text-sm">
        {file ? `${input.title}: перетащите другой файл, чтобы заменить` : input.description}
      </Typography.Text>
    </Upload.Dragger>
  );
}
