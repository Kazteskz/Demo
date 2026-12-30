/** Точка шага цепочки и линия к соседним шагам: в боковой панели и во всплывающем списке свёрнутой панели. */

interface Props {
  /** Номер шага (с 1) и число шагов в цепочке. */
  step: number;
  steps: number;
  /** Открыт инструмент этого шага. */
  active: boolean;
}

/** Ставится по ближайшей строке с position: relative; линия — половинками, поэтому строки должны идти без отступа. */
export function ChainMark({ step, steps, active }: Props) {
  const line = 'absolute left-[15px] h-1/2 w-px bg-muted opacity-70';
  return (
    <span aria-hidden data-testid="chain-step">
      {step > 1 && <span className={`${line} top-0`} />}
      {step < steps && <span className={`${line} bottom-0`} />}
      <span
        className={`absolute top-1/2 left-3 size-[7px] -translate-y-1/2 rounded-full ${active ? 'bg-accent-text' : 'bg-muted'}`}
      />
    </span>
  );
}
