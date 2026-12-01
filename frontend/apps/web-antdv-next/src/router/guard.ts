import type { Router } from 'vue-router';

import { LOGIN_PATH } from '@vben/constants';
import { preferences } from '@vben/preferences';
import { useAccessStore, useUserStore } from '@vben/stores';
import { startProgress, stopProgress } from '@vben/utils';

import { getAccessCodesApi } from '#/api/core/auth';
import { tryRestoreSession } from '#/api/request';
import { accessRoutes, coreRouteNames } from '#/router/routes';
import { useAuthStore, useWebSocketStore } from '#/store';

import { generateAccess } from './access';

let sessionRestoreAttempted = false;

export function markSessionRestoreSkipped() {
  sessionRestoreAttempted = true;
}

/**
 * 通用守卫配置
 * @param router
 */
function setupCommonGuard(router: Router) {
  // 记录已经加载的页面
  const loadedPaths = new Set<string>();

  router.beforeEach((to) => {
    to.meta.loaded = loadedPaths.has(to.path);

    // 页面加载进度条
    if (!to.meta.loaded && preferences.transition.progress) {
      startProgress();
    }
    return true;
  });

  router.afterEach((to) => {
    // 记录页面是否加载,如果已经加载，后续的页面切换动画等效果不在重复执行

    loadedPaths.add(to.path);

    // 关闭页面加载进度条
    if (preferences.transition.progress) {
      stopProgress();
    }
  });
}

/**
 * 权限访问守卫配置
 * @param router
 */
function setupAccessGuard(router: Router) {
  router.beforeEach(async (to, from) => {
    const accessStore = useAccessStore();
    const userStore = useUserStore();
    const authStore = useAuthStore();

    // 优先处理 OAuth2 回调
    if (
      to.name === 'OAuth2Callback' ||
      to.path === '/oauth2/callback' ||
      window.location.pathname === '/oauth2/callback'
    ) {
      await authStore.oauth2Login();
      // 为了兼容 vue-router hash 模式，这里直接重定向到域名
      // 再由守卫自动完成默认地址重定向
      window.location.replace(window.location.origin);
      return false;
    }

    // 首次进入无 accessToken 时，静默尝试利用 7 天 HttpOnly Refresh Cookie 恢复登录会话
    if (
      !accessStore.accessToken &&
      !sessionRestoreAttempted &&
      preferences.app.enableRefreshToken
    ) {
      sessionRestoreAttempted = true;
      const restored = await tryRestoreSession();
      if (restored) {
        try {
          const [userInfo, accessCodes] = await Promise.all([
            authStore.fetchUserInfo(),
            getAccessCodesApi(),
          ]);
          userStore.setUserInfo(userInfo);
          accessStore.setAccessCodes(accessCodes);
        } catch {
          accessStore.setAccessToken(null);
          accessStore.setAccessSessionUuid(null);
        }
      }
    }

    // 基本路由，这些路由不需要进入权限拦截
    // 但是已登录用户仍需确保菜单已生成
    if (coreRouteNames.includes(to.name as string)) {
      if (to.path === LOGIN_PATH && accessStore.accessToken) {
        return decodeURIComponent(
          (to.query?.redirect as string) ||
            userStore.userInfo?.homePath ||
            preferences.app.defaultHomePath,
        );
      }
      // 如果已登录但菜单未生成，继续执行后续逻辑生成菜单
      if (!accessStore.accessToken || accessStore.isAccessChecked) {
        return true;
      }
    }

    // accessToken 检查
    if (!accessStore.accessToken) {
      // 明确声明忽略权限访问权限，则可以访问
      if (to.meta.ignoreAccess) {
        return true;
      }

      // 没有访问权限，跳转登录页面
      if (to.fullPath !== LOGIN_PATH) {
        return {
          path: LOGIN_PATH,
          // 如不需要，直接删除 query
          query:
            to.fullPath === preferences.app.defaultHomePath
              ? {}
              : { redirect: encodeURIComponent(to.fullPath) },
          // 携带当前跳转的页面，登录后重新跳转该页面
          replace: true,
        };
      }
      return to;
    }

    // 是否已经生成过动态路由
    if (accessStore.isAccessChecked) {
      return true;
    }

    // 生成路由表
    // 当前登录用户拥有的角色标识列表
    const userInfo = userStore.userInfo || (await authStore.fetchUserInfo());
    const userRoles = userInfo.roles ?? [];

    // 生成菜单和路由
    const { accessibleMenus, accessibleRoutes } = await generateAccess({
      roles: userRoles,
      router,
      // 则会在菜单中显示，但是访问会被重定向到403
      routes: accessRoutes,
    });

    // 保存菜单信息和路由信息
    accessStore.setAccessMenus(accessibleMenus);
    accessStore.setAccessRoutes(accessibleRoutes);
    accessStore.setIsAccessChecked(true);
    const redirectPath = (to.query.redirect ??
      from.query.redirect ??
      (to.path === preferences.app.defaultHomePath
        ? userInfo.homePath || preferences.app.defaultHomePath
        : to.fullPath)) as string;

    return {
      ...router.resolve(decodeURIComponent(redirectPath)),
      replace: true,
    };
  });
}

/**
 * WebSocket 守卫配置
 * @param router
 */
export function setupWebSocketGuard(router: Router) {
  router.beforeEach(async (_) => {
    const accessStore = useAccessStore();
    const wsStore = useWebSocketStore();

    // 检查 WebSocket 连接状态
    if (accessStore.accessToken && !wsStore.isConnected) {
      wsStore.connect();
    }

    return true;
  });
}

/**
 * 项目守卫配置
 * @param router
 */
function createRouterGuard(router: Router) {
  /** 通用 */
  setupCommonGuard(router);
  /** 权限访问 */
  setupAccessGuard(router);
  /** WebSocket */
  setupWebSocketGuard(router);
}

export { createRouterGuard };
