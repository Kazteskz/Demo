/** Верхняя панель страницы: путь, название, пояснение по кнопке и место для состояния справа. */
import { InfoCircleOutlined } from '@ant-design/icons';
import { Button, Popover } from 'antd';
import type { ReactNode } from 'react';
import { Link } from 'react-router';

interface Props {
  title: string;
  /** Раздел, в котором находится страница; не задан — пути нет. */
  parent?: { to: string; label: string };
  /** Подробное описание: открывается кнопкой рядом с названием. */
  info?: string;
  extra?: ReactNode;
}

/** Одна строка на странице любого вида: название страницы больше нигде не повторяется. */
export function PageBar({ title, parent, info, extra }: Props) {
  return (
    <header className="sticky top-0 z-20 flex h-12 shrink-0 items-center gap-2 border-b border-line bg-surface px-5">
      {parent && (
        <nav aria-label="Путь" className="flex shrink-0 items-center gap-2 text-base">
          <Link to={parent.to} className="text-muted hover:text-ink">
            {parent.label}
          </Link>
          <span aria-hidden className="text-line-strong">
            /
          </span>
        </nav>
      )}
      <h1 className="m-0 truncate text-base font-semibold text-ink">{title}</h1>
      {info && (
        <Popover
          trigger="click"
          placement="bottomLeft"
          content={<p className="m-0 max-w-lg leading-relaxed">{info}</p>}
        >
          <Button type="text" size="small" icon={<InfoCircleOutlined />} aria-label="Описание" />
        </Popover>
      )}
      {extra && <div className="ml-auto pl-6">{extra}</div>}
    </header>
  );
}
