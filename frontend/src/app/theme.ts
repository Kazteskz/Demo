/**
 * Дизайн-система: токены antd — единственный источник цветов, размеров и отступов.
 * antd отдаёт их CSS-переменными (--ant-…), а src/index.css называет их для Tailwind (bg-surface, text-muted …).
 */
import { theme as antdTheme, type ThemeConfig } from 'antd';

/** Цвета светлой темы: нейтральные серые и один акцент; красный, жёлтый и зелёный — только статусы. */
const light: ThemeConfig['token'] = {
  colorPrimary: '#2952cc',
  colorInfo: '#2952cc',
  colorLink: '#2952cc',
  colorSuccess: '#1a7f4b',
  colorWarning: '#c27803',
  colorError: '#cf2f3f',
  colorTextBase: '#14171c',
  colorTextSecondary: '#4a515e',
  colorTextDescription: '#5b6270',
  colorTextPlaceholder: '#7a8190',
  colorBgLayout: '#f6f7f9',
  colorBorder: '#d3d7de',
  colorBorderSecondary: '#e5e7ec',
};

/** Цвета тёмной темы: остальные оттенки antd выводит сам. */
const dark: ThemeConfig['token'] = {
  colorPrimary: '#5878e6',
  colorInfo: '#5878e6',
  colorLink: '#a9bbfc',
  colorSuccess: '#3fae74',
  colorWarning: '#dda032',
  colorError: '#ea5a68',
  colorBgBase: '#0f1115',
  colorBgLayout: '#0f1115',
  colorBgContainer: '#16191f',
  colorBgElevated: '#1d2128',
  colorTextSecondary: '#b0b6c2',
  colorTextDescription: '#9aa1ae',
  colorTextPlaceholder: '#7f8694',
  colorBorder: '#363c47',
  colorBorderSecondary: '#272c35',
};

/** Настройки темы: плотные элементы управления, тонкие рамки, тень — только у всплывающих окон. */
export const appTheme = (isDark: boolean): ThemeConfig => ({
  algorithm: isDark ? antdTheme.darkAlgorithm : antdTheme.defaultAlgorithm,
  token: {
    ...(isDark ? dark : light),
    fontFamily: "'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, Arial, sans-serif",
    fontSize: 13,
    controlHeight: 30,
    borderRadius: 6,
    borderRadiusLG: 8,
    borderRadiusSM: 4,
    motionDurationMid: '0.12s',
    motionDurationSlow: '0.18s',
  },
  components: {
    Alert: {
      defaultPadding: '7px 12px',
      withDescriptionPadding: '10px 12px',
      withDescriptionIconSize: 16,
    },
    Button: { primaryShadow: 'none', defaultShadow: 'none', dangerShadow: 'none', fontWeight: 400 },
    // Мельче — только пояснения под полями: у подписей свой размер
    Form: {
      itemMarginBottom: 0,
      verticalLabelPadding: '0 0 3px',
      labelFontSize: 13,
      fontSize: 12,
      lineHeight: 1.35,
    },
    Input: { activeShadow: 'none' },
    Modal: { titleFontSize: 14 },
    Table: {
      cellPaddingBlockSM: 6,
      cellPaddingInlineSM: 12,
      headerBg: isDark ? '#1b1f26' : '#f6f7f9',
      headerColor: isDark ? '#9aa1ae' : '#5b6270',
      headerSplitColor: 'transparent',
      headerBorderRadius: 0,
    },
    Tabs: { horizontalMargin: '0 0 12px' },
    Upload: { padding: 8 },
  },
});
