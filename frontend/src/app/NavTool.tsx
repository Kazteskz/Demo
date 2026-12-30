/** Инструмент в развёрнутой боковой панели: ссылка, а у шага цепочки — ещё точка и линия к соседним шагам. */
import { NavLink } from 'react-router';
import { toolPath } from '@/features/tools/sections';
import type { ToolInfo } from '@/shared/api/types';

interface Props {
  tool: ToolInfo;
  /** Номер шага (с 1) и число шагов в цепочке. */
  step: number;
  steps: number;
  /** Раздел развёрнут; в закрытом видна только строка открытого инструмента, без линии цепочки. */
  open: boolean;
}

/** Линия рисуется половинками в соседних строках, поэтому между строками цепочки не должно быть отступа. */
export function NavTool({ tool, step, steps, open }: Props) {
  const linked = open && Boolean(tool.chain) && steps > 1;
  const line = 'absolute left-[15px] h-1/2 w-px bg-muted opacity-70';
  return (
    <NavLink
      to={toolPath(tool)}
      title={linked ? `${tool.title} — шаг ${step} из ${steps}, «${tool.chain}»` : tool.title}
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
          {linked && (
            <span aria-hidden data-testid="chain-step">
              {step > 1 && <span className={`${line} top-0`} />}
              {step < steps && <span className={`${line} bottom-0`} />}
              <span
                className={`absolute top-1/2 left-3 size-[7px] -translate-y-1/2 rounded-full ${isActive ? 'bg-accent-text' : 'bg-muted'}`}
              />
            </span>
          )}
          {tool.title}
        </>
      )}
    </NavLink>
  );
}
