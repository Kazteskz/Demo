/** Переход к следующему инструменту цепочки с экрана результата. */
import { ArrowRightOutlined } from '@ant-design/icons';
import { useMutation } from '@tanstack/react-query';
import { Alert, Button, Typography } from 'antd';
import { useNavigate } from 'react-router';
import { toolPath } from '@/features/tools/sections';
import type { Job, ToolInfo } from '@/shared/api/types';
import { getOutput } from './api';
import { nextFile, passFile } from './nextFile';

/** Если следующий инструмент принимает файл из цепочки (ToolInput.from_chain), таблица — правленая, когда она есть —
 * подставляется в его поле, но проверку запускает инженер. Иначе — только переход. */
export function NextStep({ job, tool }: { job: Job; tool: ToolInfo }) {
  const navigate = useNavigate();
  const file = nextFile(job, tool);
  const go = useMutation({
    mutationFn: async () => (file ? passFile(file.key, await getOutput(job.id, file.name)) : null),
    onSuccess: (state) => navigate(toolPath(tool), { state }),
  });
  return (
    <div className="flex flex-col gap-3 rounded-lg bg-(--ant-color-fill-quaternary) p-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Typography.Text type="secondary" className="min-w-0 flex-1 basis-80">
          {file
            ? `Проверьте таблицу. Дальше перейдёт «${file.name}»; если правили её в Excel, замените там файл.`
            : 'Скачайте результат, проверьте его и загрузите на следующем шаге.'}
        </Typography.Text>
        <Button
          icon={<ArrowRightOutlined />}
          iconPlacement="end"
          loading={go.isPending}
          onClick={() => go.mutate()}
        >
          Дальше: {tool.title}
        </Button>
      </div>
      {go.error && <Alert type="error" showIcon title={go.error.message} />}
    </div>
  );
}
