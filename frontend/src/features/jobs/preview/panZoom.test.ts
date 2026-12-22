/** Тесты масштаба чертежа: вписывание, неподвижная точка под курсором, пределы. */
import { describe, expect, it } from 'vitest';
import { fit, zoomAt } from './panZoom';

describe('масштаб чертежа', () => {
  it('вписывает по меньшей стороне и ставит по центру', () => {
    expect(fit({ width: 1000, height: 500 }, { width: 200, height: 200 })).toEqual({
      x: 250,
      y: 0,
      width: 500,
    });
  });

  it('точка под курсором остаётся на месте', () => {
    expect(zoomAt({ x: 100, y: 50, width: 400 }, 2, 300, 150, 400)).toEqual({
      x: -100,
      y: -50,
      width: 800,
    });
  });

  it('не уходит за пределы', () => {
    expect(zoomAt({ x: 0, y: 0, width: 400 }, 0.01, 0, 0, 400).width).toBe(200);
    expect(zoomAt({ x: 0, y: 0, width: 400 }, 1000, 0, 0, 400).width).toBe(16000);
  });
});
