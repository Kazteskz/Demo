/** Чистая математика просмотра чертежа: вписать в окно и приблизить к точке. */

/** Положение картинки в окне: левый верхний угол и ширина, пикселей. */
export interface Placement {
  x: number;
  y: number;
  width: number;
}

export interface Size {
  width: number;
  height: number;
}

const MIN_ZOOM = 0.5; // относительно вписанного в окно размера
const MAX_ZOOM = 40;

/** Картинка целиком по центру окна. */
export function fit(view: Size, image: Size): Placement {
  const scale = Math.min(view.width / image.width, view.height / image.height);
  const width = image.width * scale;
  return { x: (view.width - width) / 2, y: (view.height - image.height * scale) / 2, width };
}

/** Меняет масштаб в factor раз так, что точка (px, py) окна остаётся на месте; fitted — вписанная ширина. */
export function zoomAt(
  place: Placement,
  factor: number,
  px: number,
  py: number,
  fitted: number,
): Placement {
  const width = Math.min(Math.max(place.width * factor, fitted * MIN_ZOOM), fitted * MAX_ZOOM);
  const k = width / place.width;
  return { x: px - (px - place.x) * k, y: py - (py - place.y) * k, width };
}
