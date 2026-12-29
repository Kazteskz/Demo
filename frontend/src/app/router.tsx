/** Маршруты: страница каждого раздела (SECTIONS), под ней — его инструменты (…/tools/:toolId), и 404. */
import { createBrowserRouter } from 'react-router';
import { SECTION_IDS, SECTIONS, toolPath } from '@/features/tools/sections';
import { NotFoundPage } from '@/pages/NotFoundPage';
import { SectionPage } from '@/pages/SectionPage';
import { ToolPage } from '@/pages/ToolPage';
import { AppLayout } from './AppLayout';

export const router = createBrowserRouter([
  {
    element: <AppLayout />,
    children: [
      ...SECTION_IDS.flatMap((section) => [
        { path: SECTIONS[section].path, element: <SectionPage section={section} /> },
        { path: toolPath({ id: ':toolId', section }), element: <ToolPage /> },
      ]),
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]);
