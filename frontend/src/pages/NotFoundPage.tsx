/** Страница 404 для неизвестных адресов. */
import { Button } from 'antd';
import { useNavigate } from 'react-router';
import { PageBar } from '@/shared/ui/PageBar';

/** Сообщение и кнопка возврата к списку инструментов. */
export function NotFoundPage() {
  const navigate = useNavigate();

  return (
    <>
      <PageBar title="Страница не найдена" />
      <div className="flex flex-col items-start gap-4 p-5">
        <p className="m-0 text-muted">Такого адреса в приложении нет: проверьте ссылку.</p>
        <Button type="primary" onClick={() => void navigate('/')}>
          К списку инструментов
        </Button>
      </div>
    </>
  );
}
