/** Тема antd, светлая и тёмная: общие цвета, шрифт и скругления для всего приложения. */
import { theme as antdTheme, type ThemeConfig } from 'antd';

/** Настройки темы; цвета тёмной antd выводит сам из тех же токенов. */
export const appTheme = (dark: boolean): ThemeConfig => ({
  algorithm: dark ? antdTheme.darkAlgorithm : antdTheme.defaultAlgorithm,
  token: {
    borderRadius: 8,
    // Тёмная: тёмно-серый с синевой вместо чёрного, синий светлее. Описания в обеих темах контрастнее, чем у antd
    ...(dark
      ? {
          colorPrimary: '#4c9aff',
          colorLink: '#4c9aff',
          colorBgBase: '#12151a',
          colorTextDescription: 'rgba(255, 255, 255, 0.65)',
        }
      : {
          colorPrimary: '#1677ff',
          colorBgLayout: '#f5f7fa',
          colorTextDescription: 'rgba(0, 0, 0, 0.6)',
        }),
    fontFamily:
      "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif",
  },
});
