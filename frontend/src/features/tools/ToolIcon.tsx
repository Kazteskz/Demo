/** Значок инструмента (ToolInfo.icon) на цветной плитке. */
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

/** Цвета плитки для ToolInfo.accent; без него — синяя. */
const COLORS = {
  blue: 'bg-blue-100 text-blue-700 dark:bg-blue-500/15 dark:text-blue-300',
  teal: 'bg-teal-100 text-teal-700 dark:bg-teal-500/15 dark:text-teal-300',
  yellow: 'bg-amber-100 text-amber-700 dark:bg-amber-500/15 dark:text-amber-300',
} as const;

/** Плитка со значком; для программ чтения с экрана скрыта: рядом всегда есть название. */
export function ToolIcon({ tool }: { tool: Pick<ToolInfo, 'icon' | 'accent'> }) {
  const Icon = ICONS[tool.icon];
  return (
    <span
      aria-hidden
      className={`grid size-11 shrink-0 place-items-center rounded-xl text-xl ${COLORS[tool.accent ?? 'blue']}`}
    >
      <Icon />
    </span>
  );
}
