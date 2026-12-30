/** Прежний адрес инструментов «КЖ» (/tools/<id>, когда раздел был главной страницей) → /kj/tools/<id>. */
import { Navigate, useLocation, useParams } from 'react-router';
import { toolPath } from '@/features/tools/sections';

/** Номер задания (?job=…) сохраняется: разосланные раньше ссылки продолжают открываться. */
export function OldToolRedirect() {
  const { toolId = '' } = useParams();
  const { search } = useLocation();
  return <Navigate replace to={toolPath({ id: toolId, section: 'kj' }) + search} />;
}
