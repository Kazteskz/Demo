/** Значок инструмента (ToolInfo.icon) на нейтральной плитке: цвет в интерфейсе — только акцент и статусы. */
import {
  ApiOutlined,
  AppstoreOutlined,
  AuditOutlined,
  BookOutlined,
  CalculatorOutlined,
  DatabaseOutlined,
  DiffOutlined,
  DisconnectOutlined,
  LayoutOutlined,
  NodeIndexOutlined,
  PartitionOutlined,
  ScissorOutlined,
  ThunderboltOutlined,
  TranslationOutlined,
  UnorderedListOutlined,
} from '@ant-design/icons';
import type { ComponentType } from 'react';
import type { ToolInfo } from '@/shared/api/types';

const ICONS: Record<ToolInfo['icon'], ComponentType> = {
  scheme: PartitionOutlined,
  sheet: LayoutOutlined,
  remove: DisconnectOutlined,
  cable: NodeIndexOutlined,
  compare: DiffOutlined,
  cabinet: DatabaseOutlined,
  list: UnorderedListOutlined,
  materials: AppstoreOutlined,
  calculator: CalculatorOutlined,
  book: BookOutlined,
  split: ScissorOutlined,
  check: AuditOutlined,
  translate: TranslationOutlined,
  signals: ThunderboltOutlined,
  modules: ApiOutlined,
};

/** Плитка со значком; для программ чтения с экрана скрыта: рядом всегда есть название. */
export function ToolIcon({ tool }: { tool: Pick<ToolInfo, 'icon'> }) {
  const Icon = ICONS[tool.icon];
  return (
    <span
      aria-hidden
      className="grid size-8 shrink-0 place-items-center rounded-md border border-line bg-canvas text-base text-muted"
    >
      <Icon />
    </span>
  );
}
