/** Переход к следующему инструменту цепочки с экрана результата. */
import { ArrowRightOutlined } from '@ant-design/icons';
import { Button, Typography } from 'antd';
import { useNavigate } from 'react-router';
import { toolPath } from '@/features/tools/sections';
import type { ToolInfo } from '@/shared/api/types';

/** Файл сам не передаётся: между шагами его проверяет и правит инженер. */
export function NextStep({ tool }: { tool: ToolInfo }) {
  const navigate = useNavigate();
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-(--ant-color-fill-quaternary) p-4">
      <Typography.Text type="secondary">
        Скачайте результат, проверьте его и загрузите на следующем шаге.
      </Typography.Text>
      <Button
        icon={<ArrowRightOutlined />}
        iconPlacement="end"
        onClick={() => void navigate(toolPath(tool))}
      >
        Дальше: {tool.title}
      </Button>
    </div>
  );
}
