/** Страница 404 для неизвестных адресов. */
import { Button, Result } from 'antd';
import { useNavigate } from 'react-router';

/** Сообщение и кнопка возврата к списку инструментов. */
export function NotFoundPage() {
  const navigate = useNavigate();

  return (
    <Result
      status="404"
      title="Страница не найдена"
      extra={
        <Button type="primary" onClick={() => void navigate('/')}>
          К списку инструментов
        </Button>
      }
    />
  );
}
