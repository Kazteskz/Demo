/** Страница раздела («КЖ», «Смета», «Обследование», «Сигналы», «Архив»): заголовок и инструменты. */
import { RecentJobs } from '@/features/jobs/RecentJobs';
import { SECTIONS } from '@/features/tools/sections';
import { ToolsList } from '@/features/tools/ToolsList';
import type { ToolSection } from '@/shared/api/types';
import { PageHeader } from '@/shared/ui/PageHeader';

/** Тексты раздела — из SECTIONS; на главной («КЖ») под инструментами — недавние задания всех разделов. */
export function SectionPage({ section }: { section: ToolSection }) {
  const { title, description } = SECTIONS[section];
  return (
    <div className="flex flex-col gap-8">
      <PageHeader title={title} description={description} />
      <ToolsList section={section} />
      {section === 'kj' && <RecentJobs />}
    </div>
  );
}
