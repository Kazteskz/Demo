/** Содержимое окна просмотра: PDF средствами браузера, чертёж картинкой, Excel и CSV таблицей. */
import { drawingUrl, inlineUrl } from '../api';
import { DrawingView } from './DrawingView';
import { isDrawing, isPdf } from './previewKind';
import type { TableEdits } from './useTableEdits';
import { WorkbookView } from './WorkbookView';

/** table — правка таблицы; у PDF и чертежей её режим не включается. */
export function PreviewContent({ jobId, table }: { jobId: string; table: TableEdits }) {
  const filename = table.current;
  if (isPdf(filename)) {
    return (
      <iframe
        className="h-full w-full border-0"
        src={inlineUrl(jobId, filename)}
        title={filename}
      />
    );
  }
  if (isDrawing(filename)) return <DrawingView src={drawingUrl(jobId, filename)} name={filename} />;
  return <WorkbookView jobId={jobId} filename={filename} table={table} />;
}
