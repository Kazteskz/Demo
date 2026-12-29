/** Заголовок страницы: ссылка назад, значок, название и пояснение. */
import { LeftOutlined } from '@ant-design/icons';
import { Typography } from 'antd';
import type { ReactNode } from 'react';
import { Link } from 'react-router';

interface Props {
  title: string;
  description: string;
  icon?: ReactNode;
  /** Куда ведёт «назад»; не задано — ссылки нет. */
  back?: { to: string; label: string };
}

/** Общий для разделов и инструментов. */
export function PageHeader({ title, description, icon, back }: Props) {
  return (
    <header>
      {back && (
        <Link
          to={back.to}
          className="mb-4 inline-flex items-center gap-2 text-blue-600 hover:underline dark:text-blue-400"
        >
          <LeftOutlined className="text-xs" />
          {back.label}
        </Link>
      )}
      <div className="flex gap-4">
        {icon}
        <div>
          <Typography.Title level={2} className="!mt-0 !mb-1">
            {title}
          </Typography.Title>
          <Typography.Text type="secondary">{description}</Typography.Text>
        </div>
      </div>
    </header>
  );
}
