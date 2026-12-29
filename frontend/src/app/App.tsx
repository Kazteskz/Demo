/** Корень приложения: провайдеры antd (тема, русская локаль), TanStack Query (запросы к API) и роутер. */
import { StyleProvider } from '@ant-design/cssinjs';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { App as AntApp, ConfigProvider } from 'antd';
import ruRU from 'antd/locale/ru_RU';
import dayjs from 'dayjs';
import 'dayjs/locale/ru';
import { RouterProvider } from 'react-router';
import { router } from './router';
import { appTheme } from './theme';
import { useThemeMode } from './themeMode';

// Названия месяцев и начало недели в календаре antd
dayjs.locale('ru');

/** Кэш запросов: одна повторная попытка, без перезапроса при возврате на вкладку. */
const queryClient = new QueryClient({
  defaultOptions: { queries: { retry: 1, refetchOnWindowFocus: false } },
});

/** Подключает провайдеры и роутер. StyleProvider кладёт стили antd в CSS-слой antd (см. index.css). */
export function App() {
  const { dark } = useThemeMode();
  return (
    <StyleProvider layer>
      <ConfigProvider locale={ruRU} theme={appTheme(dark)}>
        <AntApp>
          <QueryClientProvider client={queryClient}>
            <RouterProvider router={router} />
          </QueryClientProvider>
        </AntApp>
      </ConfigProvider>
    </StyleProvider>
  );
}
