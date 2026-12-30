/** Маршруты: главная, страница каждого раздела (SECTIONS), под ней — его инструменты (…/tools/:toolId), и 404. */
import { createBrowserRouter } from 'react-router';
import { SECTION_IDS, SECTIONS, toolPath } from '@/features/tools/sections';
import { HomePage } from '@/pages/HomePage';
import { NotFoundPage } from '@/pages/NotFoundPage';
import { SectionPage } from '@/pages/SectionPage';
import { ToolPage } from '@/pages/ToolPage';
import { AppLayout } from './AppLayout';
import { OldToolRedirect } from './OldToolRedirect';

export const router = createBrowserRouter([
  {
    element: <AppLayout />,
    children: [
      { path: '/', element: <HomePage /> },
      { path: '/tools/:toolId', element: <OldToolRedirect /> },
      ...SECTION_IDS.flatMap((section) => [
        { path: SECTIONS[section].path, element: <SectionPage section={section} /> },
        { path: toolPath({ id: ':toolId', section }), element: <ToolPage /> },
      ]),
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]);
