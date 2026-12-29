/** Страница раздела («КЖ», «Смета», «Обследование», «Сигналы», «Архив»): заголовок и инструменты. */
import { SECTIONS } from '@/features/tools/sections';
import { ToolsList } from '@/features/tools/ToolsList';
import type { ToolSection } from '@/shared/api/types';
import { PageHeader } from '@/shared/ui/PageHeader';

/** Тексты раздела — из SECTIONS. */
export function SectionPage({ section }: { section: ToolSection }) {
  const { title, description } = SECTIONS[section];
  return (
    <div className="flex flex-col gap-8">
      <PageHeader title={title} description={description} />
      <ToolsList section={section} />
    </div>
  );
}
