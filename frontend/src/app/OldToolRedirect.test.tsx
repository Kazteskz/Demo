/** Тест прежних ссылок на инструменты «КЖ»: ведут на новый адрес вместе с номером задания. */
import { render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router';
import { expect, it } from 'vitest';
import { OldToolRedirect } from './OldToolRedirect';

/** Показывает адрес, на котором оказался пользователь. */
function Address() {
  const { pathname, search } = useLocation();
  return <p>{pathname + search}</p>;
}

it('прежняя ссылка открывает то же задание', () => {
  render(
    <MemoryRouter initialEntries={['/tools/gks?job=abc']}>
      <Routes>
        <Route path="/tools/:toolId" element={<OldToolRedirect />} />
        <Route path="/kj/tools/:toolId" element={<Address />} />
      </Routes>
    </MemoryRouter>,
  );
  expect(screen.getByText('/kj/tools/gks?job=abc')).toBeInTheDocument();
});
