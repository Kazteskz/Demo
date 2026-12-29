/** Общий каркас страниц: шапка с названием приложения, разделами и выбором темы, область контента. */
import { ToolOutlined } from '@ant-design/icons';
import { Layout, Typography } from 'antd';
import { Link, Outlet } from 'react-router';
import { useAppMeta } from '@/shared/api/useAppMeta';
import { HeaderNav } from './HeaderNav';
import { ThemeSwitch } from './ThemeSwitch';

/** Шапка с названием из /api/meta (ссылка на главную), разделами и выбором темы, контент текущего маршрута. */
export function AppLayout() {
  const { data: meta } = useAppMeta();

  return (
    <Layout className="min-h-screen">
      <Layout.Header className="flex items-center !bg-(--ant-color-bg-container) border-b border-(--ant-color-border-secondary) !px-6 gap-8">
        <Link to="/" className="flex items-center gap-3">
          <span className="grid size-8 place-items-center rounded-lg bg-blue-600 text-white">
            <ToolOutlined />
          </span>
          <Typography.Text strong className="!text-lg">
            {meta?.name ?? 'Инструменты'}
          </Typography.Text>
        </Link>
        <HeaderNav />
        <ThemeSwitch />
      </Layout.Header>
      <Layout.Content className="mx-auto w-full max-w-6xl p-6">
        <Outlet />
      </Layout.Content>
    </Layout>
  );
}
