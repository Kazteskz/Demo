/** Маршруты: раздел «КЖ» (список и страницы инструментов), раздел «Смета», 404. */
import { createBrowserRouter } from 'react-router';
import { EstimatePage } from '@/pages/EstimatePage';
import { NotFoundPage } from '@/pages/NotFoundPage';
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
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]);
