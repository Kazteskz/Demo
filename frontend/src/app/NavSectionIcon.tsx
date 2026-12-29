/** Раздел в свёрнутой боковой панели: значок и список инструментов при наведении. */
import { Dropdown } from 'antd';
import { Link, useLocation } from 'react-router';
import { SECTIONS, toolPath } from '@/features/tools/sections';
import type { ToolInfo, ToolSection } from '@/shared/api/types';

interface Props {
  section: ToolSection;
  tools: ToolInfo[];
  active: boolean;
}

/** Нажатие открывает страницу раздела: на ней те же инструменты, если меню при наведении недоступно. */
export function NavSectionIcon({ section, tools, active }: Props) {
  const { pathname } = useLocation();
  const { path, label, icon: Icon } = SECTIONS[section];
  return (
    <Dropdown
      placement="bottomLeft"
      menu={{
        selectedKeys: tools.filter((tool) => toolPath(tool) === pathname).map((tool) => tool.id),
        items: [
          {
            key: section,
            type: 'group',
            label,
            children: tools.map((tool) => ({
              key: tool.id,
              label: <Link to={toolPath(tool)}>{tool.title}</Link>,
            })),
          },
        ],
      }}
    >
      <Link
        to={path}
        aria-label={label}
        className={`grid h-9 w-full shrink-0 place-items-center rounded-md text-base ${
          active ? 'bg-accent-soft text-accent-text' : 'text-muted hover:bg-hover hover:text-ink'
        }`}
      >
        <Icon />
      </Link>
    </Dropdown>
  );
}
