/** Поля параметров запуска инструмента (проценты, суммы, данные штампа) перед обработкой. */
import { Form } from 'antd';
import type { ReactNode } from 'react';
import type { ParamOption, ToolParam } from '@/shared/api/types';
import { ParamInput } from './ParamInput';
import { isEmpty, type ParamValue, type ParamValues } from './useJobParams';

interface Props {
  params: ToolParam[];
  values: ParamValues;
  /** Варианты параметров multi (Job.options): ключ параметра → список. */
  options?: Record<string, ParamOption[]>;
  disabled: boolean;
  onChange: (key: string, value: ParamValue | null) => void;
}

/** Звёздочка после подписи, а не перед ней: подписи полей стоят на одной линии. */
function requiredMark(label: ReactNode, { required }: { required: boolean }) {
  return (
    <span>
      {label}
      {required && <span className="text-danger"> *</span>}
    </span>
  );
}

const LONG_HELP = 90; // знаков: длиннее — в половине ширины пояснение растянулось бы на много строк

/** Поля во всю ширину всегда. */
const WIDE_TYPES: ToolParam['type'][] = ['select', 'flag', 'multi'];

/** Место поля в сетке: многострочное, выбор, галочки и поле с длинным пояснением — во всю ширину, фамилия — в начале строки, чтобы роспись встала рядом. */
function placement(param: ToolParam, next: ToolParam | undefined): string | undefined {
  const wide =
    param.multiline || WIDE_TYPES.includes(param.type) || param.description.length > LONG_HELP;
  if (wide) return 'col-span-full';
  return next?.type === 'image' ? 'col-start-1' : undefined;
}

/** Поля в два столбца с пояснениями; пустое обязательное поле подсвечено. */
export function ParamsForm({ params, values, options, disabled, onChange }: Props) {
  return (
    <Form
      layout="vertical"
      disabled={disabled}
      requiredMark={requiredMark}
      className="grid grid-cols-2 gap-x-4 gap-y-3"
    >
      {params.map((param, index) => {
        const value = values[param.key] ?? null;
        const missing = param.required && isEmpty(value);
        return (
          <Form.Item
            key={param.key}
            label={param.type === 'flag' ? undefined : param.title} // у галочки подпись своя
            required={param.required && (param.default === null || param.default === undefined)}
            validateStatus={missing ? 'error' : undefined}
            help={
              missing
                ? `Укажите значение. ${param.type === 'text' ? param.description : ''}`.trim()
                : param.description || undefined
            }
            className={placement(param, params[index + 1])}
          >
            <ParamInput
              param={param}
              value={value}
              options={options?.[param.key]}
              onChange={(next) => onChange(param.key, next)}
            />
          </Form.Item>
        );
      })}
    </Form>
  );
}
