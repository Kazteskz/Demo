/**
 * Маршруты: раздел «КЖ» (/, /tools/:id), «Смета» (/estimate, /estimate/tools/:id),
 * «Обследование» (/survey, /survey/tools/:id), «Сигналы» (/signals, /signals/tools/:id),
 * «Архив» (/archive, /archive/tools/:id), 404.
 */
import { createBrowserRouter } from 'react-router';
import { ArchivePage } from '@/pages/ArchivePage';
import { EstimatePage } from '@/pages/EstimatePage';
import { NotFoundPage } from '@/pages/NotFoundPage';
import { SignalsPage } from '@/pages/SignalsPage';
import { SurveyPage } from '@/pages/SurveyPage';
import { ToolPage } from '@/pages/ToolPage';
import { ToolsPage } from '@/pages/ToolsPage';
import { AppLayout } from './AppLayout';

export const router = createBrowserRouter([
  {
    element: <AppLayout />,
    children: [
      { index: true, element: <ToolsPage /> },
      { path: 'tools/:toolId', element: <ToolPage /> },
      { path: 'estimate', element: <EstimatePage /> },
      { path: 'estimate/tools/:toolId', element: <ToolPage /> },
      { path: 'survey', element: <SurveyPage /> },
      { path: 'survey/tools/:toolId', element: <ToolPage /> },
      { path: 'signals', element: <SignalsPage /> },
      { path: 'signals/tools/:toolId', element: <ToolPage /> },
      { path: 'archive', element: <ArchivePage /> },
      { path: 'archive/tools/:toolId', element: <ToolPage /> },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]);
