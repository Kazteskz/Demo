/** Разделы приложения в шапке: «КЖ» и «Смета». */
import { Menu } from 'antd';
import { Link, useLocation } from 'react-router';

/** Раздел «Смета» живёт под /estimate, всё остальное (список и страницы инструментов) — раздел «КЖ». */
const ESTIMATE_PATH = '/estimate';

const items = [
  { key: 'kj', label: <Link to="/">КЖ</Link> },
  { key: 'estimate', label: <Link to={ESTIMATE_PATH}>Смета</Link> },
];

/** Горизонтальное меню разделов; активный раздел выбирается по текущему адресу. */
export function HeaderNav() {
  const { pathname } = useLocation();
  const selected = pathname.startsWith(ESTIMATE_PATH) ? 'estimate' : 'kj';

  return (
    <Menu
      mode="horizontal"
      selectedKeys={[selected]}
      items={items}
      className="min-w-0 flex-1 border-b-0!"
    />
  );
}
