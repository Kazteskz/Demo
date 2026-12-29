/** Страница раздела («КЖ», «Смета», «Обследование», «Сигналы», «Архив»): заголовок и инструменты. */
import { RecentJobs } from '@/features/jobs/RecentJobs';
import { SECTIONS } from '@/features/tools/sections';
import { ToolsList } from '@/features/tools/ToolsList';
import type { ToolSection } from '@/shared/api/types';
import { PageBar } from '@/shared/ui/PageBar';

/** Тексты раздела — из SECTIONS; на главной («КЖ») под инструментами — недавние задания всех разделов. */
export function SectionPage({ section }: { section: ToolSection }) {
  const { title, description } = SECTIONS[section];
  return (
    <>
      <PageBar title={title} />
      <div className="flex w-full max-w-screen-2xl flex-col gap-6 px-5 py-6">
        <p className="m-0 max-w-3xl text-muted">{description}</p>
        <ToolsList section={section} />
        {section === 'kj' && <RecentJobs />}
      </div>
    </>
  );
}
