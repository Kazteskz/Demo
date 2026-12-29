/** Боковая панель: название приложения, разделы с инструментами, тема и сворачивание. */
import { MenuFoldOutlined, MenuUnfoldOutlined, ToolOutlined } from '@ant-design/icons';
import { Button, Tooltip } from 'antd';
import { Link, useLocation } from 'react-router';
import { SECTION_IDS, sectionOf } from '@/features/tools/sections';
import { useAllTools } from '@/features/tools/useTools';
import type { ToolSection } from '@/shared/api/types';
import { useAppMeta } from '@/shared/api/useAppMeta';
import { useStoredState } from '@/shared/lib/useStoredState';
import { NavSection } from './NavSection';
import { NavSectionIcon } from './NavSectionIcon';
import { ThemeSwitch } from './ThemeSwitch';

const NARROW = 1100; // уже — панель сначала свёрнута, чтобы не отнимать место у таблиц

/** Свёрнутость и закрытые разделы запоминаются в браузере; «Архив» сначала закрыт. */
export function Sidebar() {
  const { data: meta } = useAppMeta();
  const { data: tools = [] } = useAllTools();
  const active = sectionOf(useLocation().pathname);
  const [collapsed, setCollapsed] = useStoredState('sidebarCollapsed', window.innerWidth < NARROW);
  const [closed, setClosed] = useStoredState<ToolSection[]>('sidebarClosed', ['archive']);
  const name = meta?.name ?? 'Инструменты';
  const toggleLabel = collapsed ? 'Развернуть панель' : 'Свернуть панель';

  return (
    <aside
      className={`flex shrink-0 flex-col border-r border-line bg-canvas ${collapsed ? 'w-13' : 'w-60'}`}
    >
      <Link
        to="/"
        aria-label={name}
        className="flex h-12 shrink-0 items-center gap-2.5 px-3 text-ink hover:text-ink"
      >
        <span className="grid size-7 shrink-0 place-items-center rounded-md bg-accent text-white">
          <ToolOutlined />
        </span>
        {!collapsed && <span className="truncate text-base font-semibold">{name}</span>}
      </Link>
      <nav
        aria-label="Инструменты"
        className="flex min-h-0 flex-1 flex-col gap-1 overflow-y-auto p-2"
      >
        {SECTION_IDS.map((id) => {
          const items = tools.filter((tool) => tool.section === id);
          if (collapsed) {
            return <NavSectionIcon key={id} section={id} tools={items} active={id === active} />;
          }
          return (
            <NavSection
              key={id}
              section={id}
              tools={items}
              active={id === active}
              open={!closed.includes(id)}
              onToggle={() =>
                setClosed(closed.includes(id) ? closed.filter((s) => s !== id) : [...closed, id])
              }
            />
          );
        })}
      </nav>
      <div
        className={`flex items-center border-t border-line p-2 ${collapsed ? 'flex-col gap-1' : 'justify-between'}`}
      >
        <ThemeSwitch />
        <Tooltip title={toggleLabel} placement="right">
          <Button
            type="text"
            icon={collapsed ? <MenuUnfoldOutlined /> : <MenuFoldOutlined />}
            aria-label={toggleLabel}
            aria-expanded={!collapsed}
            onClick={() => setCollapsed(!collapsed)}
          />
        </Tooltip>
      </div>
    </aside>
  );
}
