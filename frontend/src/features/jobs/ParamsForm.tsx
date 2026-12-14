/** Поля параметров запуска инструмента (проценты, индекс, суммы) перед расчётом. */
import { Form, InputNumber } from 'antd';
import type { ToolParam } from '@/shared/api/types';
import type { ParamValues } from './useJobParams';

interface Props {
  params: ToolParam[];
  values: ParamValues;
  disabled: boolean;
  onChange: (key: string, value: number | null) => void;
}

/** Сетка числовых полей с единицами и пояснениями; пустое обязательное поле подсвечено. */
export function ParamsForm({ params, values, disabled, onChange }: Props) {
  return (
    <Form
      layout="vertical"
      disabled={disabled}
      className="grid gap-x-6 sm:grid-cols-2 lg:grid-cols-3"
    >
      {params.map((param) => {
        const value = values[param.key] ?? null;
        return (
          <Form.Item
            key={param.key}
            label={param.title}
            required={param.default === null || param.default === undefined}
            validateStatus={value === null ? 'error' : undefined}
            help={value === null ? 'Укажите значение' : param.description || undefined}
            className="!mb-4"
          >
            <InputNumber
              aria-label={param.title}
              className="!w-full"
              value={value}
              min={param.min ?? undefined}
              max={param.max ?? undefined}
              step={param.step}
              decimalSeparator=","
              suffix={param.unit || undefined}
              onChange={(next) => onChange(param.key, typeof next === 'number' ? next : null)}
            />
          </Form.Item>
        );
      })}
    </Form>
  );
}
