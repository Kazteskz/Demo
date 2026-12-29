/** Разделы приложения: адрес, название в шапке, заголовок и пояснение на странице раздела. */
import type { ToolInfo, ToolSection } from '@/shared/api/types';

interface Section {
  path: string;
  label: string;
  title: string;
  description: string;
}

/** Порядок записей — порядок в шапке. */
export const SECTIONS: Record<ToolSection, Section> = {
  kj: {
    path: '/',
    label: 'КЖ',
    title: 'Кабельные журналы',
    description: 'Обработка кабельных журналов, словарей шкафов и спецификаций.',
  },
  estimate: {
    path: '/estimate',
    label: 'Смета',
    title: 'Смета',
    description:
      'Задание сметчику из PDF проекта, спецификация и ведомости работ на листах со штампом, раскладка затрат локальных смет по статьям.',
  },
  survey: {
    path: '/survey',
    label: 'Обследование',
    title: 'Обследование',
    description:
      'Перед выездом — книга обследования из старого проекта SICAM SAS, после — нарезка на файлы заказчика и сверка файлов, заполненных разными людьми.',
  },
  signals: {
    path: '/signals',
    label: 'Сигналы',
    title: 'Сигналы',
    description:
      'Перевод наименований сигналов и перенос сигналов из старого проекта SICAM SAS в новый проект EPLAN.',
  },
  archive: {
    path: '/archive',
    label: 'Архив',
    title: 'Архив',
    description: 'Прежние инструменты раздела «КЖ». Они работают как раньше.',
  },
};

export const SECTION_IDS = Object.keys(SECTIONS) as ToolSection[];

/** Адрес страницы инструмента: под адресом своего раздела, чтобы в шапке горел этот раздел; «КЖ» — под корнем. */
export function toolPath(tool: Pick<ToolInfo, 'id' | 'section'>): string {
  return `${SECTIONS[tool.section].path.replace(/\/$/, '')}/tools/${tool.id}`;
}
