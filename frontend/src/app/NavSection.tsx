/** Раздел в развёрнутой боковой панели: ссылка на страницу раздела и его инструменты. */
import { DownOutlined, RightOutlined } from '@ant-design/icons';
import { Link } from 'react-router';
import { SECTIONS } from '@/features/tools/sections';
import { toolRows } from '@/features/tools/toolRows';
import type { ToolInfo, ToolSection } from '@/shared/api/types';
import { NavTool } from './NavTool';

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
      {toolRows(tools).map((row) =>
        row.map((tool, index) => (
          <NavTool key={tool.id} tool={tool} step={index + 1} steps={row.length} open={open} />
        )),
      )}
    </div>
  );
}
