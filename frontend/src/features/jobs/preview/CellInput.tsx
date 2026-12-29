/** Поле ввода внутри ячейки листа: текст или выбор из списка. */
import { Input, Select } from 'antd';
import { useRef, useState } from 'react';

interface Props {
  label: string;
  text: string;
  choices?: string[];
  onCommit: (text: string) => void;
  onCancel: () => void;
}

/** Enter или щелчок мимо — принять, Esc — отменить, Shift+Enter — новая строка; из списка — сразу при выборе. */
export function CellInput({ label, text, choices, onCommit, onCancel }: Props) {
  const [value, setValue] = useState(text);
  const closed = useRef(false); // Esc и Enter убирают поле, а с ним приходит ещё и blur

  /** Закрывает поле один раз. */
  function close(action: () => void) {
    if (closed.current) return;
    closed.current = true;
    action();
  }

  if (choices) {
    return (
      <Select
        autoFocus
        defaultOpen
        size="small"
        className="w-full"
        aria-label={label}
        value={text || undefined}
        options={choices.map((choice) => ({ value: choice, label: choice }))}
        popupMatchSelectWidth={false}
        onChange={(choice: string) => close(() => onCommit(choice))}
        onBlur={() => close(onCancel)}
      />
    );
  }
  return (
    <Input.TextArea
      autoFocus
      autoSize
      size="small"
      aria-label={label}
      value={value}
      onChange={(event) => setValue(event.target.value)}
      onBlur={() => close(() => onCommit(value))}
      onKeyDown={(event) => {
        if (event.key === 'Escape') close(onCancel);
        if (event.key === 'Enter' && !event.shiftKey) {
          event.preventDefault();
          close(() => onCommit(value));
        }
      }}
    />
  );
}
