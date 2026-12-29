/** Передача результата следующему инструменту цепочки: какой файл и как он попадает на его страницу. */
import type { Job, ToolInfo } from '@/shared/api/types';

/** Состояние перехода (location.state): файлы, уже выбранные в полях следующего инструмента. */
interface PassedState {
  passed: Record<string, File[]>;
}

/** Файл, который пойдёт дальше, и поле для него; правленая копия важнее исходной. Нечего передать — undefined. */
export function nextFile(job: Job, next: ToolInfo): { key: string; name: string } | undefined {
  const key = next.inputs.find((input) => input.from_chain)?.key;
  const table = job.outputs.find((name) => name.toLowerCase().endsWith('.xlsx'));
  if (!key || !table) return undefined;
  return { key, name: job.edited[table] ?? table };
}

/** Состояние перехода с файлом в поле key. */
export const passFile = (key: string, file: File): PassedState => ({ passed: { [key]: [file] } });

/** Файлы, переданные при переходе, только для полей inputs; пришли не так — пусто. */
export function passedFiles(state: unknown, tool: ToolInfo): Record<string, File[]> {
  const passed = (state as Partial<PassedState> | null)?.passed ?? {};
  return Object.fromEntries(
    tool.inputs.flatMap(({ key }) => {
      const files = (passed[key] ?? []).filter((file) => file instanceof File);
      return files.length ? [[key, files]] : [];
    }),
  );
}
