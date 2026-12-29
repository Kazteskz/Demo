/** Кнопка выбора темы в боковой панели. */
import { DesktopOutlined, MoonOutlined, SunOutlined } from '@ant-design/icons';
import { Button, Dropdown } from 'antd';
import { setThemeMode, THEME_MODES, useThemeMode } from './themeMode';

const OPTIONS = {
  system: { label: 'Как в системе', icon: <DesktopOutlined /> },
  light: { label: 'Светлая', icon: <SunOutlined /> },
  dark: { label: 'Тёмная', icon: <MoonOutlined /> },
} as const;

/** Значок показывает выбранный режим, по нажатию — меню из трёх режимов. */
export function ThemeSwitch() {
  const { mode } = useThemeMode();
  return (
    <Dropdown
      trigger={['click']}
      placement="topLeft"
      menu={{
        selectable: true,
        selectedKeys: [mode],
        items: THEME_MODES.map((key) => ({
          key,
          ...OPTIONS[key],
          onClick: () => setThemeMode(key),
        })),
      }}
    >
      <Button type="text" icon={OPTIONS[mode].icon} aria-label={`Тема: ${OPTIONS[mode].label}`} />
    </Dropdown>
  );
}
