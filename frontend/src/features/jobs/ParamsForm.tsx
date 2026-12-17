/** Поля параметров запуска инструмента (проценты, суммы, данные штампа) перед обработкой. */
import { Form } from 'antd';
import type { ToolParam } from '@/shared/api/types';
import { ParamInput } from './ParamInput';
import { isEmpty, type ParamValue, type ParamValues } from './useJobParams';

interface Props {
  params: ToolParam[];
  values: ParamValues;
  disabled: boolean;
  onChange: (key: string, value: ParamValue | null) => void;
}

/** Сетка полей с пояснениями; пустое обязательное поле подсвечено, многострочное и выбор — во всю ширину. */
export function ParamsForm({ params, values, disabled, onChange }: Props) {
  // Росписи стоят парами с фамилиями: при четырёх столбцах пары не разрываются
  const columns = params.some((p) => p.type === 'image') ? 'lg:grid-cols-4' : 'lg:grid-cols-3';

  return (
    <Form
      layout="vertical"
      disabled={disabled}
      className={`grid gap-x-6 sm:grid-cols-2 ${columns}`}
    >
      {params.map((param) => {
        const value = values[param.key] ?? null;
        const missing = param.required && isEmpty(value);
        return (
          <Form.Item
            key={param.key}
            label={param.title}
            required={param.required && (param.default === null || param.default === undefined)}
            validateStatus={missing ? 'error' : undefined}
            help={
              missing
                ? `Укажите значение. ${param.type === 'text' ? param.description : ''}`.trim()
                : param.description || undefined
            }
            className={param.multiline || param.type === 'select' ? '!mb-4 col-span-full' : '!mb-4'}
          >
            <ParamInput
              param={param}
              value={value}
              onChange={(next) => onChange(param.key, next)}
            />
          </Form.Item>
        );
      })}
    </Form>
  );
}
