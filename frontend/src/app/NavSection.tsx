/** Раздел в развёрнутой боковой панели: ссылка на страницу раздела и его инструменты. */
import { DownOutlined, RightOutlined } from '@ant-design/icons';
import { Link, NavLink } from 'react-router';
import { SECTIONS, toolPath } from '@/features/tools/sections';
import type { ToolInfo, ToolSection } from '@/shared/api/types';

interface Props {
  section: ToolSection;
  tools: ToolInfo[];
  /** Открыта страница этого раздела или его инструмента. */
  active: boolean;
  open: boolean;
  onToggle: () => void;
}

/** У закрытого раздела остаётся видна строка открытого инструмента: по ней понятно, где пользователь. */
export function NavSection({ section, tools, active, open, onToggle }: Props) {
  const { path, label, icon: Icon } = SECTIONS[section];
  return (
    <div className="group/section">
      <div className="flex h-8 items-center rounded-md hover:bg-hover">
        <Link
          to={path}
          className={`flex min-w-0 flex-1 items-center gap-2.5 self-stretch rounded-md px-2 font-semibold hover:text-ink ${active ? 'text-ink' : 'text-muted'}`}
        >
          <span className={active ? 'text-accent-text' : undefined}>
            <Icon />
          </span>
          {label}
        </Link>
        <button
          type="button"
          aria-expanded={open}
          aria-label={`${open ? 'Свернуть' : 'Развернуть'} раздел «${label}»`}
          onClick={onToggle}
          className="grid size-8 cursor-pointer place-items-center rounded-md text-[10px] text-muted hover:text-ink"
        >
          {open ? <DownOutlined /> : <RightOutlined />}
        </button>
      </div>
      {tools.map((tool) => (
        <NavLink
          key={tool.id}
          to={toolPath(tool)}
          title={tool.title}
          className={({ isActive }) =>
            `h-7 items-center truncate rounded-md pr-2 pl-8 leading-7 ${open || isActive ? 'block' : 'hidden'} ${
              isActive
                ? 'bg-accent-soft font-medium text-accent-text'
                : 'text-ink hover:bg-hover hover:text-ink'
            }`
          }
        >
          {tool.title}
        </NavLink>
      ))}
    </div>
  );
}
