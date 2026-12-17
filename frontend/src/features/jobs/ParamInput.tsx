/** Поле ввода одного параметра запуска: число, текст, дата, картинка или выбор — по описанию инструмента. */
import { DatePicker, Input, InputNumber, Radio } from 'antd';
import dayjs from 'dayjs';
import type { ToolParam } from '@/shared/api/types';
import { ImageInput } from './ImageInput';
import type { ParamValue } from './useJobParams';

interface Props {
  param: ToolParam;
  value: ParamValue | null;
  onChange: (value: ParamValue | null) => void;
}

const ISO_DATE = 'YYYY-MM-DD';

/** Дата хранится строкой «ГГГГ-ММ-ДД», показывается как ДД.ММ.ГГГГ; очищенный текст — пустая строка. */
export function ParamInput({ param, value, onChange }: Props) {
  if (param.type === 'date') {
    return (
      <DatePicker
        aria-label={param.title}
        className="!w-full"
        format="DD.MM.YYYY"
        allowClear={!param.required}
        value={value ? dayjs(String(value), ISO_DATE) : null}
        onChange={(next) => onChange(next ? next.format(ISO_DATE) : null)}
      />
    );
  }
  if (param.type === 'select') {
    return (
      <Radio.Group
        aria-label={param.title}
        className="!flex flex-col gap-2"
        options={param.options}
        value={value}
        onChange={(event) => onChange(String(event.target.value))}
      />
    );
  }
  if (param.type === 'image') {
    return <ImageInput label={param.title} value={String(value ?? '')} onChange={onChange} />;
  }
  if (param.type === 'text') {
    const Field = param.multiline ? Input.TextArea : Input;
    return (
      <Field
        aria-label={param.title}
        value={String(value ?? '')}
        {...(param.multiline && { autoSize: { minRows: 2 } })}
        onChange={(event) => onChange(event.target.value)}
      />
    );
  }
  return (
    <InputNumber
      aria-label={param.title}
      className="!w-full"
      value={typeof value === 'number' ? value : null}
      min={param.min ?? undefined}
      max={param.max ?? undefined}
      step={param.step}
      decimalSeparator=","
      suffix={param.unit || undefined}
      onChange={(next) => onChange(typeof next === 'number' ? next : null)}
    />
  );
}
