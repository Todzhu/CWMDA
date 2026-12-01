/**
 * 该文件可自行根据业务逻辑进行调整
 */
import type { RequestClientOptions } from '@vben/request';

import { useAppConfig } from '@vben/hooks';
import { preferences } from '@vben/preferences';
import {
  authenticateResponseInterceptor,
  defaultResponseInterceptor,
  errorMessageResponseInterceptor,
  RequestClient,
} from '@vben/request';
import { useAccessStore } from '@vben/stores';

import { message } from 'antdv-next';

import { useAuthStore } from '#/store';

import { refreshTokenApi } from './core';

const { apiURL } = useAppConfig(import.meta.env, import.meta.env.PROD);

let inflightTokenRefresh: null | Promise<string> = null;

/**
 * 单飞 Token 刷新：供 requestClient 拦截器与流式请求共享，避免并发 401 重复刷新
 */
export async function refreshAccessToken(options?: {
  silentError?: boolean;
}): Promise<string> {
  if (!inflightTokenRefresh) {
    inflightTokenRefresh = (async () => {
      const accessStore = useAccessStore();
      const resp = await refreshTokenApi(options);
      const newToken = resp.access_token;
      accessStore.setAccessToken(newToken);
      accessStore.setAccessSessionUuid(resp.session_uuid);
      return newToken;
    })().finally(() => {
      inflightTokenRefresh = null;
    });
  }
  return inflightTokenRefresh;
}

/**
 * 静默尝试利用 HttpOnly Refresh Cookie 恢复 7 天保持登录会话（未登录或过期时不弹出错误提示）
 */
export async function tryRestoreSession(): Promise<boolean> {
  try {
    const token = await refreshAccessToken({ silentError: true });
    return Boolean(token);
  } catch {
    return false;
  }
}

function createRequestClient(baseURL: string, options?: RequestClientOptions) {
  const client = new RequestClient({
    ...options,
    baseURL,
  });

  /**
   * 重新认证逻辑
   */
  async function doReAuthenticate() {
    console.warn('Access token or refresh token is invalid or expired. ');
    const accessStore = useAccessStore();
    const authStore = useAuthStore();
    accessStore.setAccessToken(null);
    accessStore.setAccessSessionUuid(null);
    if (
      preferences.app.loginExpiredMode === 'modal' &&
      accessStore.isAccessChecked
    ) {
      accessStore.setLoginExpired(true);
    } else {
      await authStore.logout();
    }
  }

  /**
   * 刷新token逻辑
   */
  async function doRefreshToken() {
    return refreshAccessToken();
  }

  function formatToken(token: null | string) {
    return token ? `Bearer ${token}` : null;
  }

  // 请求头处理
  client.addRequestInterceptor({
    fulfilled: async (config) => {
      const accessStore = useAccessStore();

      config.headers.Authorization = formatToken(accessStore.accessToken);
      config.headers['Accept-Language'] = preferences.app.locale;
      return config;
    },
  });

  // 处理返回的响应数据格式
  client.addResponseInterceptor(
    defaultResponseInterceptor({
      codeField: 'code',
      dataField: 'data',
      successCode: 200,
    }),
  );

  // token过期的处理
  client.addResponseInterceptor(
    authenticateResponseInterceptor({
      client,
      doReAuthenticate,
      doRefreshToken,
      enableRefreshToken: preferences.app.enableRefreshToken,
      formatToken,
    }),
  );

  // 通用的错误处理,如果没有进入上面的错误处理逻辑，就会进入这里
  client.addResponseInterceptor(
    errorMessageResponseInterceptor((msg: string, error) => {
      if ((error?.config as undefined | { silentError?: boolean })?.silentError) {
        return;
      }
      // 这里可以根据业务进行定制,你可以拿到 error 内的信息进行定制化处理，根据不同的 code 做不同的提示，而不是直接使用 message.error 提示 msg
      // 当前mock接口返回的错误字段是 error 或者 message
      const responseData = error?.response?.data ?? {};
      const errorMessage =
        responseData?.detail ??
        responseData?.error ??
        responseData?.msg ??
        error?.msg ??
        '';
      // 如果没有错误信息，则会根据状态码进行提示
      message.error(errorMessage || msg);
    }),
  );

  return client;
}

function createMiniRequestClient(
  baseURL: string,
  options?: RequestClientOptions,
) {
  const client = new RequestClient({
    ...options,
    baseURL,
  });

  // 处理返回的响应数据格式
  client.addResponseInterceptor(
    defaultResponseInterceptor({
      codeField: 'code',
      dataField: 'data',
      successCode: 200,
    }),
  );

  // 通用的错误处理
  client.addResponseInterceptor(
    errorMessageResponseInterceptor((msg: string, error) => {
      if ((error?.config as undefined | { silentError?: boolean })?.silentError) {
        return;
      }
      const responseData = error?.response?.data ?? {};
      const errorMessage =
        responseData?.detail ??
        responseData?.error ??
        responseData?.msg ??
        error?.msg ??
        '';
      message.error(errorMessage || msg);
    }),
  );

  return client;
}

export const requestClient = createRequestClient(apiURL, {
  responseReturn: 'data',
});

export const miniRequestClient = createMiniRequestClient(apiURL, {
  responseReturn: 'data',
});

export const baseRequestClient = new RequestClient({ baseURL: apiURL });

export interface AuthenticatedRawRequestConfig {
  signal?: AbortSignal;
  silentError?: boolean;
  timeout?: number;
}

/**
 * 统一经由 requestClient 获取受鉴权保护的文件 Blob（自动注入 Token 并处理 401 刷新）
 */
export async function fetchAuthenticatedBlob(
  url: string,
  config?: AuthenticatedRawRequestConfig,
): Promise<Blob> {
  return requestClient.get<Blob>(url, {
    ...config,
    responseType: 'blob',
    responseReturn: 'body',
  } as any);
}

/**
 * 统一经由 requestClient 获取受鉴权保护的纯文本（自动注入 Token 并处理 401 刷新）
 */
export async function fetchAuthenticatedText(
  url: string,
  config?: AuthenticatedRawRequestConfig,
): Promise<string> {
  return requestClient.get<string>(url, {
    ...config,
    responseType: 'text',
    responseReturn: 'body',
  } as any);
}

/**
 * 统一经由 requestClient 获取受鉴权保护的原始 JSON 文件（如 ECharts 产物 JSON）
 */
export async function fetchAuthenticatedJson<T = unknown>(
  url: string,
  config?: AuthenticatedRawRequestConfig,
): Promise<T> {
  return requestClient.get<T>(url, {
    ...config,
    responseReturn: 'body',
  } as any);
}

/**
 * 受鉴权保护的流式 Fetch（仅用于需截断读取前 N MB 的大文件预览场景），遇到 401 自动触发单飞刷新并重试一次
 */
export async function fetchAuthenticatedStream(
  url: string,
  signal?: AbortSignal,
): Promise<Response> {
  const resolvedUrl =
    /^https?:\/\//i.test(url) || !apiURL ? url : `${apiURL}${url}`;
  const buildHeaders = (token: null | string): HeadersInit =>
    token ? { Authorization: `Bearer ${token}` } : {};

  const accessStore = useAccessStore();
  let response = await fetch(resolvedUrl, {
    headers: buildHeaders(accessStore.accessToken),
    signal,
  });

  if (response.status === 401 && preferences.app.enableRefreshToken) {
    try {
      const newToken = await refreshAccessToken();
      response = await fetch(resolvedUrl, {
        headers: buildHeaders(newToken),
        signal,
      });
    } catch {
      // 保留原始 401 响应由调用方统一处理
    }
  }
  return response;
}
