/** Инструмент в развёрнутой боковой панели: ссылка, а у шага цепочки — ещё точка и линия к соседним шагам. */
import { NavLink } from 'react-router';
import { toolPath } from '@/features/tools/sections';
import { stepTitle } from '@/features/tools/toolRows';
import type { ToolInfo } from '@/shared/api/types';
import { ChainMark } from './ChainMark';

interface Props {
  tool: ToolInfo;
  /** Номер шага (с 1) и число шагов в цепочке. */
  step: number;
  steps: number;
  /** Раздел развёрнут; в закрытом видна только строка открытого инструмента, без линии цепочки. */
  open: boolean;
}

/** Между строками цепочки не должно быть отступа: линия (ChainMark) рисуется половинками в соседних строках. */
export function NavTool({ tool, step, steps, open }: Props) {
  const linked = open && Boolean(tool.chain) && steps > 1;
  return (
    <NavLink
      to={toolPath(tool)}
      title={linked ? stepTitle(tool, step, steps) : tool.title}
      className={({ isActive }) =>
        `relative h-7 items-center truncate rounded-md pr-2 pl-8 leading-7 ${open || isActive ? 'block' : 'hidden'} ${
          isActive
            ? 'bg-accent-soft font-medium text-accent-text'
            : 'text-ink hover:bg-hover hover:text-ink'
        }`
      }
    >
      {({ isActive }) => (
        <>
          {linked && <ChainMark step={step} steps={steps} active={isActive} />}
          {tool.title}
        </>
      )}
    </NavLink>
  );
}
