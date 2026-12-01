import { initPreferences, updatePreferences } from '@vben/preferences';
import { unmountGlobalLoading } from '@vben/utils';

import { overridesPreferences } from './preferences';

import 'antdv-next/dist/reset.css';

/**
 * 应用初始化完成之后再进行页面加载渲染
 */
async function initApplication() {
  // name用于指定项目唯一标识
  // 用于区分不同项目的偏好设置以及存储数据的key前缀以及其他一些需要隔离的数据
  const env = import.meta.env.PROD ? 'prod' : 'dev';
  const appVersion = import.meta.env.VITE_APP_VERSION;
  const namespace = `${import.meta.env.VITE_APP_NAMESPACE}-${appVersion}-${env}`;

  // app偏好设置初始化
  await initPreferences({
    namespace,
    overrides: overridesPreferences,
  });

  // 强制锁定瑞士精密仪器亮色主题与工业壳层，避免旧版本地缓存覆盖新设计系统
  updatePreferences({
    app: {
      enablePreferences: false,
      layout: 'header-sidebar-nav',
    },
    header: {
      height: 48,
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
      height: 36,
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

  // 启动应用并挂载
  // vue应用主要逻辑及视图
  const { bootstrap } = await import('./bootstrap');
  await bootstrap(namespace);

  // 移除并销毁loading
  unmountGlobalLoading();
}

initApplication();
