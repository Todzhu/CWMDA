import type { Recordable } from '@vben/types';

import type { CaptchaResult, LoginParams, MyUserInfo } from '#/api';

import { ref } from 'vue';
import { useRouter } from 'vue-router';

import { LOGIN_PATH } from '@vben/constants';
import { preferences } from '@vben/preferences';
import { resetAllStores, useAccessStore, useUserStore } from '@vben/stores';

import { notification } from 'antdv-next';
import { defineStore } from 'pinia';

import {
  getAccessCodesApi,
  getCaptchaApi,
  getUserInfoApi,
  exchangeOAuth2CodeApi,
  loginApi,
  logoutApi,
} from '#/api';
import { $t } from '#/locales';
import { markSessionRestoreSkipped } from '#/router/guard';
import { useDictStore, useWebSocketStore } from '#/store';

export const useAuthStore = defineStore('auth', () => {
  const accessStore = useAccessStore();
  const userStore = useUserStore();
  const dictStore = useDictStore();
  const router = useRouter();

  const loginLoading = ref(false);

  /**
   * 登陆验证码
   */
  async function captcha() {
    const res: CaptchaResult = await getCaptchaApi();
    accessStore.setCaptchaUuid(res.uuid);
    return res;
  }

  /**
   * 异步处理登录操作
   * Asynchronously handle the login process
   * @param params 登录表单数据
   */
  async function authLogin(
    params: Recordable<any>,
    onSuccess?: () => Promise<void> | void,
  ) {
    // 异步处理用户登录操作并获取 accessToken
    let userInfo: MyUserInfo | null = null;
    try {
      loginLoading.value = true;
      accessStore.setAccessCodes([]);
      accessStore.setAccessMenus([]);
      accessStore.setAccessRoutes([]);
      accessStore.setIsAccessChecked(false);
      const { access_token, session_uuid } = await loginApi(
        params as LoginParams,
      );

      // 如果成功获取到 accessToken
      if (access_token) {
        accessStore.setAccessToken(access_token);
        accessStore.setAccessSessionUuid(session_uuid);

        // 获取用户信息并存储到 accessStore 中
        const [fetchUserInfoResult, accessCodes] = await Promise.all([
          fetchUserInfo(),
          getAccessCodesApi(),
        ]);

        userInfo = fetchUserInfoResult;

        userStore.setUserInfo(userInfo);
        accessStore.setAccessCodes(accessCodes);

        if (accessStore.loginExpired) {
          accessStore.setLoginExpired(false);
        } else {
          const redirect = router.currentRoute.value.query?.redirect;
          const targetPath =
            typeof redirect === 'string' && redirect
              ? decodeURIComponent(redirect)
              : userInfo.homePath || preferences.app.defaultHomePath;
          onSuccess ? await onSuccess?.() : await router.push(targetPath);
        }

        // 初始化WebSocket连接
        const wsStore = useWebSocketStore();
        wsStore.connect();

        if (userInfo?.nickname) {
          notification.success({
            description: `${$t('authentication.loginSuccessDesc')}:${userInfo?.nickname}`,
            duration: 3,
            title: $t('authentication.loginSuccess'),
          });
        }
      }
    } finally {
      loginLoading.value = false;
    }

    return {
      userInfo,
    };
  }

  async function oauth2Login() {
    const params = new URLSearchParams(window.location.search);
    const code = params.get('code');

    if (code) {
      const { access_token, session_uuid } = await exchangeOAuth2CodeApi({
        code,
      });
      accessStore.setAccessToken(access_token);
      accessStore.setAccessSessionUuid(session_uuid);
      return true;
    }

    console.error('Missing OAuth2 exchange code');
    return false;
  }

  async function logout(redirect: boolean = true) {
    markSessionRestoreSkipped();
    try {
      await logoutApi();
    } catch {
      // 不做任何处理
    }
    resetAllStores();
    accessStore.setLoginExpired(false);

    // 回登录页带上当前路由地址
    await router.replace({
      path: LOGIN_PATH,
      query: redirect
        ? {
            redirect: encodeURIComponent(router.currentRoute.value.fullPath),
          }
        : {},
    });
  }

  async function fetchUserInfo() {
    let userInfo: MyUserInfo | null = null;
    userInfo = await getUserInfoApi();
    userStore.setUserInfo(userInfo);
    dictStore.resetCache();
    return userInfo;
  }

  function $reset() {
    loginLoading.value = false;
  }

  return {
    $reset,
    captcha,
    authLogin,
    oauth2Login,
    fetchUserInfo,
    loginLoading,
    logout,
  };
});
