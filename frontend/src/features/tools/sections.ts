/** Разделы приложения: адрес, название и значок в навигации, заголовок и пояснение на странице раздела. */
import {
  CalculatorOutlined,
  InboxOutlined,
  NodeIndexOutlined,
  SolutionOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons';
import type { ComponentType } from 'react';
import type { ToolInfo, ToolSection } from '@/shared/api/types';

interface Section {
  path: string;
  label: string;
  icon: ComponentType;
  title: string;
  description: string;
}

/** Порядок записей — порядок в навигации. */
export const SECTIONS: Record<ToolSection, Section> = {
  kj: {
    path: '/',
    label: 'КЖ',
    icon: NodeIndexOutlined,
    title: 'Кабельные журналы',
    description: 'Обработка кабельных журналов, словарей шкафов и спецификаций.',
  },
  estimate: {
    path: '/estimate',
    label: 'Смета',
    icon: CalculatorOutlined,
    title: 'Смета',
    description:
      'Задание сметчику из PDF проекта, спецификация и ведомости работ на листах со штампом, раскладка затрат локальных смет по статьям.',
  },
  survey: {
    path: '/survey',
    label: 'Обследование',
    icon: SolutionOutlined,
    title: 'Обследование',
    description:
      'Перед выездом — книга обследования из старого проекта SICAM SAS, после — нарезка на файлы заказчика и сверка файлов, заполненных разными людьми.',
  },
  signals: {
    path: '/signals',
    label: 'Сигналы',
    icon: ThunderboltOutlined,
    title: 'Сигналы',
    description:
      'Перевод наименований сигналов и перенос сигналов из старого проекта SICAM SAS в новый проект EPLAN.',
  },
  archive: {
    path: '/archive',
    label: 'Архив',
    icon: InboxOutlined,
    title: 'Архив',
    description: 'Прежние инструменты раздела «КЖ». Они работают как раньше.',
  },
};

export const SECTION_IDS = Object.keys(SECTIONS) as ToolSection[];

/** Раздел страницы по её адресу; всё, что не под другими разделами, — «КЖ». */
export function sectionOf(pathname: string): ToolSection {
  return SECTION_IDS.find((id) => id !== 'kj' && pathname.startsWith(SECTIONS[id].path)) ?? 'kj';
}

/** Адрес страницы инструмента: под адресом своего раздела, чтобы в навигации был отмечен этот раздел; «КЖ» — под корнем. */
export function toolPath(tool: Pick<ToolInfo, 'id' | 'section'>): string {
  return `${SECTIONS[tool.section].path.replace(/\/$/, '')}/tools/${tool.id}`;
}
