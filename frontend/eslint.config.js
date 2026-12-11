/** Настройки ESLint, включая правила слоёв pages → features → shared и запрет AG Grid вне shared/grid. */
import js from '@eslint/js';
import reactHooks from 'eslint-plugin-react-hooks';
import reactRefresh from 'eslint-plugin-react-refresh';
import globals from 'globals';
import tseslint from 'typescript-eslint';

const agGrid = {
  group: ['ag-grid-*'],
  message: 'AG Grid подключается только в shared/grid/DataGrid.',
};
const pages = {
  group: ['@/pages', '@/pages/*'],
  message: 'Зависимости только вниз: pages → features → shared.',
};
const features = { group: ['@/features', '@/features/*'], message: pages.message };
const app = { group: ['@/app', '@/app/*'], message: pages.message };

export default tseslint.config(
  { ignores: ['dist', 'src/shared/api/schema.d.ts'] },
  {
    // TypeChecked: правила с учётом типов — забытые await, промисы в обработчиках, лишние приведения
    extends: [js.configs.recommended, ...tseslint.configs.recommendedTypeChecked],
    files: ['**/*.{ts,tsx}'],
    languageOptions: {
      globals: globals.browser,
      parserOptions: { projectService: true, tsconfigRootDir: import.meta.dirname },
    },
    plugins: { 'react-hooks': reactHooks, 'react-refresh': reactRefresh },
    rules: {
      ...reactHooks.configs.recommended.rules,
      'react-refresh/only-export-components': ['warn', { allowConstantExport: true }],
      'no-restricted-imports': ['error', { patterns: [agGrid] }],
    },
  },
  {
    files: ['src/pages/**'],
    rules: { 'no-restricted-imports': ['error', { patterns: [agGrid, app] }] },
  },
  {
    files: ['src/features/**'],
    rules: { 'no-restricted-imports': ['error', { patterns: [agGrid, app, pages] }] },
  },
  {
    files: ['src/shared/**'],
    rules: { 'no-restricted-imports': ['error', { patterns: [agGrid, app, pages, features] }] },
  },
  {
    files: ['src/shared/grid/**'],
    rules: { 'no-restricted-imports': ['error', { patterns: [app, pages, features] }] },
  },
  {
    files: ['src/app/**'],
    rules: { 'no-restricted-imports': ['error', { patterns: [agGrid] }] },
  },
);
