/** Просмотр чертежа DXF или листов EPLAN: картинка с масштабом колесом и кнопками, перемещение — мышью. */
import { ExpandOutlined, MinusOutlined, PlusOutlined } from '@ant-design/icons';
import { Alert, Button, Space, Spin } from 'antd';
import { useState } from 'react';
import { usePanZoom } from './usePanZoom';

const STEP = 1.5;

/** Открывается целиком в окне, фон белый и в тёмной теме (линии чертежа тёмные); чертёж не загрузился — сообщение вместо картинки. */
export function DrawingView({ src, name }: { src: string; name: string }) {
  const [failed, setFailed] = useState(false);
  const { viewRef, place, onLoad, reset, zoom, onPointerDown, onPointerMove } = usePanZoom();
  if (failed) {
    return (
      <Alert
        type="error"
        showIcon
        title="Не удалось показать чертёж"
        description="Скачайте файл и откройте его в AutoCAD или EPLAN."
      />
    );
  }
  return (
    <div className="flex h-full flex-col gap-3">
      <Space.Compact>
        <Button icon={<MinusOutlined />} aria-label="Уменьшить" onClick={() => zoom(1 / STEP)} />
        <Button icon={<PlusOutlined />} aria-label="Увеличить" onClick={() => zoom(STEP)} />
        <Button icon={<ExpandOutlined />} onClick={reset}>
          Целиком
        </Button>
      </Space.Compact>
      <div
        ref={viewRef}
        className="relative min-h-0 flex-1 cursor-grab touch-none overflow-hidden border border-gray-200 bg-white dark:border-slate-700 active:cursor-grabbing"
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
      >
        <img
          src={src}
          alt={name}
          draggable={false}
          className={`absolute max-w-none select-none ${place ? '' : 'invisible'}`}
          style={place ? { left: place.x, top: place.y, width: place.width } : undefined}
          onLoad={({ currentTarget: img }) =>
            onLoad({ width: img.naturalWidth, height: img.naturalHeight })
          }
          onError={() => setFailed(true)}
        />
        {!place && <Spin size="large" className="!absolute top-1/2 left-1/2" />}
      </div>
    </div>
  );
}
