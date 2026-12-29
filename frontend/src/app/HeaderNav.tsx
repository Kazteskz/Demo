/** Разделы приложения в шапке (features/tools/sections). */
import { Menu } from 'antd';
import { Link, useLocation } from 'react-router';
import { SECTION_IDS, SECTIONS } from '@/features/tools/sections';

const items = SECTION_IDS.map((id) => ({
  key: id,
  label: <Link to={SECTIONS[id].path}>{SECTIONS[id].label}</Link>,
}));

/** Горизонтальное меню разделов; активный раздел — по текущему адресу, всё, что не под другими, — «КЖ». */
export function HeaderNav() {
  const { pathname } = useLocation();
  const selected =
    SECTION_IDS.find((id) => id !== 'kj' && pathname.startsWith(SECTIONS[id].path)) ?? 'kj';

  return (
    <Menu
      mode="horizontal"
      selectedKeys={[selected]}
      items={items}
      className="min-w-0 flex-1 border-b-0!"
    />
  );
}
