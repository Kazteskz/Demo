/** Разделы приложения в шапке: «КЖ», «Смета», «Обследование», «Сигналы» и «Архив». */
import { Menu } from 'antd';
import { Link, useLocation } from 'react-router';

/** Разделы со своим адресом; всё, что не под ними, — раздел «КЖ». */
const SECTION_PATHS = {
  estimate: '/estimate',
  survey: '/survey',
  signals: '/signals',
  archive: '/archive',
} as const;

const items = [
  { key: 'kj', label: <Link to="/">КЖ</Link> },
  { key: 'estimate', label: <Link to={SECTION_PATHS.estimate}>Смета</Link> },
  { key: 'survey', label: <Link to={SECTION_PATHS.survey}>Обследование</Link> },
  { key: 'signals', label: <Link to={SECTION_PATHS.signals}>Сигналы</Link> },
  { key: 'archive', label: <Link to={SECTION_PATHS.archive}>Архив</Link> },
];

/** Горизонтальное меню разделов; активный раздел выбирается по текущему адресу. */
export function HeaderNav() {
  const { pathname } = useLocation();
  const selected =
    Object.entries(SECTION_PATHS).find(([, path]) => pathname.startsWith(path))?.[0] ?? 'kj';

  return (
    <Menu
      mode="horizontal"
      selectedKeys={[selected]}
      items={items}
      className="min-w-0 flex-1 border-b-0!"
    />
  );
}
