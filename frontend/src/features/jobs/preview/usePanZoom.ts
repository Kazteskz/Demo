/** Масштаб колесом и перемещение мышью для картинки в окне просмотра. */
import { useEffect, useRef, useState, type PointerEvent } from 'react';
import { fit, zoomAt, type Placement, type Size } from './panZoom';

const WHEEL_SPEED = 0.002;
const LINE_HEIGHT = 16; // пикселей в «строке» прокрутки: так считает колесо Firefox

/** Положение картинки (null, пока не загружена) и обработчики; viewRef — на окно, onLoad — на картинку. */
export function usePanZoom() {
  const viewRef = useRef<HTMLDivElement>(null);
  const [image, setImage] = useState<Size | null>(null);
  const [place, setPlace] = useState<Placement | null>(null);

  const fitted = (size: Size): Placement => {
    const view = viewRef.current;
    return fit({ width: view?.clientWidth ?? 1, height: view?.clientHeight ?? 1 }, size);
  };

  useEffect(() => {
    const view = viewRef.current;
    if (!view || !image) return;
    // Не через onWheel: React вешает его пассивным, и Ctrl+колесо меняло бы масштаб всей страницы
    const onWheel = (event: WheelEvent) => {
      event.preventDefault();
      const box = view.getBoundingClientRect();
      const base = fit({ width: view.clientWidth, height: view.clientHeight }, image).width;
      const delta = event.deltaMode === 1 ? event.deltaY * LINE_HEIGHT : event.deltaY;
      const factor = Math.exp(-delta * WHEEL_SPEED);
      setPlace(
        (p) => p && zoomAt(p, factor, event.clientX - box.left, event.clientY - box.top, base),
      );
    };
    view.addEventListener('wheel', onWheel, { passive: false });
    return () => view.removeEventListener('wheel', onWheel);
  }, [image]);

  return {
    viewRef,
    place,
    onLoad: (size: Size) => {
      setImage(size);
      setPlace(fitted(size));
    },
    reset: () => image && setPlace(fitted(image)),
    zoom: (factor: number) => {
      const view = viewRef.current;
      if (!view || !image) return;
      const base = fitted(image).width;
      setPlace((p) => p && zoomAt(p, factor, view.clientWidth / 2, view.clientHeight / 2, base));
    },
    onPointerDown: (event: PointerEvent<HTMLElement>) =>
      event.currentTarget.setPointerCapture(event.pointerId),
    onPointerMove: (event: PointerEvent<HTMLElement>) => {
      if (!event.currentTarget.hasPointerCapture(event.pointerId)) return;
      const { movementX, movementY } = event;
      setPlace((p) => p && { ...p, x: p.x + movementX, y: p.y + movementY });
    },
  };
}
