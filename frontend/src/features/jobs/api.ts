/** Запросы заданий: загрузка файлов с проверкой, запуск, ссылки на скачивание результата и шаблонов. */
import { api, ApiError, unwrap } from '@/shared/api/client';
import type { CellEdit, Job, WorkbookPreview } from '@/shared/api/types';

/** Создаёт задание: каждый файл — поле формы с именем ключа входа (ToolInput.key), у входа с несколькими
 * файлами поле повторяется. */
export async function createJob(toolId: string, files: Record<string, File[]>): Promise<Job> {
  const form = new FormData();
  for (const [key, list] of Object.entries(files)) {
    for (const file of list) form.append(key, file, file.name);
  }
  return unwrap(
    await api.POST('/api/tools/{tool_id}/jobs', {
      params: { path: { tool_id: toolId } },
      // Схема тела описана как произвольные поля-файлы; отправляем FormData как есть
      body: form as unknown as Record<string, string>,
      bodySerializer: (body) => body as unknown as FormData,
    }),
  );
}

/** Текущее состояние задания. */
export async function getJob(jobId: string): Promise<Job> {
  return unwrap(await api.GET('/api/jobs/{job_id}', { params: { path: { job_id: jobId } } }));
}

/** Запускает обработку проверенного задания с параметрами (ToolParam.key → значение). */
export async function runJob(
  jobId: string,
  params: Record<string, number | string> = {},
): Promise<Job> {
  return unwrap(
    await api.POST('/api/jobs/{job_id}/run', {
      params: { path: { job_id: jobId } },
      body: { params },
    }),
  );
}

/** Адрес для скачивания готового файла задания. */
export function downloadUrl(jobId: string, filename: string): string {
  return `/api/jobs/${jobId}/files/${encodeURIComponent(filename)}`;
}

/** Адрес готового файла для показа в окне браузера (PDF), без скачивания; панель миниатюр скрыта. */
export function inlineUrl(jobId: string, filename: string): string {
  return `${downloadUrl(jobId, filename)}?inline=true#navpanes=0`;
}

/** Адрес чертежа DXF, переведённого сервером в картинку SVG. */
export function drawingUrl(jobId: string, filename: string): string {
  return `${downloadUrl(jobId, filename)}/drawing`;
}

/** Листы готового файла Excel или CSV для просмотра. */
export async function getPreview(jobId: string, filename: string): Promise<WorkbookPreview> {
  return unwrap(
    await api.GET('/api/jobs/{job_id}/files/{filename}/preview', {
      params: { path: { job_id: jobId, filename } },
    }),
  );
}

/** Записывает правки ячеек в копию файла (все или ни одной); её имя — в job.edited. */
export async function saveCells(jobId: string, filename: string, edits: CellEdit[]): Promise<Job> {
  return unwrap(
    await api.POST('/api/jobs/{job_id}/files/{filename}/cells', {
      params: { path: { job_id: jobId, filename } },
      body: { edits },
    }),
  );
}

/** Строит остальные файлы результата заново по таблице с правками. */
export async function rebuildJob(jobId: string): Promise<Job> {
  return unwrap(
    await api.POST('/api/jobs/{job_id}/rebuild', { params: { path: { job_id: jobId } } }),
  );
}

/** Готовый файл целиком: чтобы передать его следующему инструменту. */
export async function getOutput(jobId: string, filename: string): Promise<File> {
  const response = await fetch(downloadUrl(jobId, filename));
  if (!response.ok) throw new ApiError(`Не удалось получить файл «${filename}».`, response.status);
  return new File([await response.blob()], filename);
}

/** Адрес шаблона входного файла (у входа задан ToolInput.template). */
export function templateUrl(toolId: string, inputKey: string): string {
  return `/api/tools/${encodeURIComponent(toolId)}/templates/${encodeURIComponent(inputKey)}`;
}

/** Меняет выбранные листы (ключ входа → лист); сервер сразу проверяет файл заново. */
export async function selectSheets(jobId: string, sheets: Record<string, string>): Promise<Job> {
  return unwrap(
    await api.POST('/api/jobs/{job_id}/sheets', {
      params: { path: { job_id: jobId } },
      body: { sheets },
    }),
  );
}
