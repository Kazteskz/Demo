/** Правая часть страницы до проверки: что делает инструмент или что сейчас делает сервер. */
import { Spin } from 'antd';

/** busy — подпись к индикатору; null — сервер ничего не делает. Долю выполненного сервер не сообщает. */
export function UploadHint({ text, busy }: { text: string; busy: string | null }) {
  if (busy) {
    return (
      <div role="status" className="flex items-center gap-3 text-base">
        <Spin size="small" />
        {busy}
      </div>
    );
  }
  return (
    <div className="max-w-2xl">
      <h2 className="mt-0 mb-2 text-base font-semibold">Что делает инструмент</h2>
      <p className="m-0 text-base leading-relaxed text-muted">{text}</p>
    </div>
  );
}
