/** Единое отображение загрузки, ошибки и пустого результата для данных из useQuery. */
import { Alert, Empty, Spin } from 'antd';
import type { ReactNode } from 'react';

interface QueryLike<T> {
  data: T | undefined;
  isPending: boolean;
  error: Error | null;
}

interface Props<T> {
  query: QueryLike<T>;
  empty: string;
  children: (data: T) => ReactNode;
}

/** Показывает спиннер, ошибку или текст empty (нет данных / пустой массив); иначе — children(data). */
export function QueryState<T>({ query, empty, children }: Props<T>) {
  if (query.isPending) {
    return (
      <div className="flex justify-center py-16">
        <Spin size="large" />
      </div>
    );
  }
  if (query.error) {
    return (
      <Alert
        type="error"
        showIcon
        title="Не удалось загрузить данные"
        description={query.error.message}
      />
    );
  }
  const { data } = query;
  if (data === undefined || (Array.isArray(data) && data.length === 0)) {
    return (
      <div className="rounded-lg border border-dashed border-(--ant-color-border) bg-(--ant-color-bg-container) py-12">
        <Empty description={empty} />
      </div>
    );
  }
  return <>{children(data)}</>;
}
