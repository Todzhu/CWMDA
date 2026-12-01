import { defineOverridesPreferences } from '@vben/preferences';

/**
 * @description 项目配置文件（瑞士精密仪器风 · 锁定默认亮色工业主题）
 * 只需要覆盖项目中的一部分配置，不需要的配置不用覆盖，会自动使用默认配置
 */
export const overridesPreferences = defineOverridesPreferences({
  app: {
    accessMode: 'backend',
    defaultAvatar: '/avatar.jpg',
    enablePreferences: false,
    enableRefreshToken: true,
    layout: 'header-sidebar-nav',
    name: import.meta.env.VITE_APP_TITLE,
  },
  breadcrumb: {
    enable: true,
    showIcon: false,
    styleType: 'normal',
  },
  footer: {
    enable: false,
  },
  header: {
    height: 48,
    mode: 'fixed',
  },
  logo: {
    fit: 'contain',
    source: '/cwmda-logo.png',
    sourceDark: '/cwmda-logo.png',
  },
  navigation: {
    styleType: 'plain',
  },
  sidebar: {
    width: 192,
  },
  tabbar: {
    enable: true,
    height: 36,
    keepAlive: true,
    styleType: 'plain',
  },
  theme: {
    builtinType: 'custom',
    colorDestructive: 'hsl(0 72.2% 50.6%)',
    colorPrimary: 'hsl(20.5 90.2% 48.2%)',
    colorSuccess: 'hsl(142.1 71.8% 29.2%)',
    colorWarning: 'hsl(32.1 94.6% 37.6%)',
    mode: 'light',
    radius: '0.1875',
    semiDarkHeader: false,
    semiDarkSidebar: false,
    semiDarkSidebarSub: false,
  },
  widget: {
    themeToggle: false,
  },
});
