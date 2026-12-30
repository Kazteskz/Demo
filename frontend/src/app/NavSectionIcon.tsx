/** Раздел в свёрнутой боковой панели: значок и список инструментов при наведении, шаги цепочек связаны линией. */
import { Dropdown } from 'antd';
import { Link, useLocation } from 'react-router';
import { SECTIONS, toolPath } from '@/features/tools/sections';
import { stepTitle, toolRows } from '@/features/tools/toolRows';
import type { ToolInfo, ToolSection } from '@/shared/api/types';
import { ChainMark } from './ChainMark';

interface Props {
  section: ToolSection;
  tools: ToolInfo[];
  active: boolean;
}

/** Нажатие открывает страницу раздела: на ней те же инструменты, если меню при наведении недоступно. */
export function NavSectionIcon({ section, tools, active }: Props) {
  const { pathname } = useLocation();
  const { path, label, icon: Icon } = SECTIONS[section];
  const rows = toolRows(tools);
  const isLinked = (row: ToolInfo[]) => Boolean(row[0]?.chain) && row.length > 1;
  // Место под линию — у всех строк, чтобы названия стояли ровно; в разделе без цепочек оно не нужно
  const indent = rows.some(isLinked) ? 'block pl-5' : 'block';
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
            children: rows.flatMap((row) =>
              row.map((tool, index) => ({
                key: tool.id,
                label: (
                  <Link
                    to={toolPath(tool)}
                    className={indent}
                    title={isLinked(row) ? stepTitle(tool, index + 1, row.length) : undefined}
                  >
                    {isLinked(row) && (
                      <ChainMark
                        step={index + 1}
                        steps={row.length}
                        active={toolPath(tool) === pathname}
                      />
                    )}
                    {tool.title}
                  </Link>
                ),
              })),
            ),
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
