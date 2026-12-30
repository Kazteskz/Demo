/** Главная страница: недавние задания всех разделов. Инструменты — на страницах разделов. */
import { RecentJobs } from '@/features/jobs/RecentJobs';
import { PageBar } from '@/shared/ui/PageBar';

/** Открывается по названию приложения в боковой панели. */
export function HomePage() {
  return (
    <>
      <PageBar title="Недавние задания" />
      <div className="w-full max-w-screen-2xl px-5 py-6">
        <RecentJobs />
      </div>
    </>
  );
}
