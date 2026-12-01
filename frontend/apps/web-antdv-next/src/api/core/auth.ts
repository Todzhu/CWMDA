import { miniRequestClient, requestClient } from '#/api/request';

export interface CaptchaResult {
  is_enabled: boolean;
  expire_seconds: number;
  uuid: string;
  image: string;
}

export interface LoginParams {
  username: string;
  password: string;
  uuid?: string;
  captcha?: string;
  remember_me?: boolean;
}

export interface LoginResult {
  access_token: string;
  session_uuid: string;
}

export type RefreshTokenResult = LoginResult;

export interface OAuth2ExchangeParams {
  code: string;
}

export interface RegisterEmailCaptchaParams {
  email: string;
}

export interface RegisterParams {
  email: string;
  password: string;
  confirm_password: string;
  captcha: string;
}

export interface PasswordResetEmailCaptchaParams {
  email: string;
}

export interface PasswordResetParams {
  captcha: string;
  confirm_password: string;
  email: string;
  new_password: string;
}

/**
 * 登录验证码
 */
export async function getCaptchaApi() {
  return requestClient.get<CaptchaResult>('/api/v1/auth/captcha');
}

/**
 * 登录
 */
export async function loginApi(data: LoginParams) {
  return requestClient.post<LoginResult>('/api/v1/auth/login', data, {
    withCredentials: true,
  });
}

/**
 * Send registration email captcha
 */
export async function sendRegisterEmailCaptchaApi(
  data: RegisterEmailCaptchaParams,
) {
  return requestClient.post('/api/v1/auth/register/email-captcha', data);
}

/**
 * Register
 */
export async function registerApi(data: RegisterParams) {
  return requestClient.post('/api/v1/auth/register', data);
}

/** Send a password-reset email captcha without revealing account existence. */
export async function sendPasswordResetEmailCaptchaApi(
  data: PasswordResetEmailCaptchaParams,
) {
  return requestClient.post<{ cooldown_seconds: number }>(
    '/api/v1/auth/password-reset/email-captcha',
    data,
  );
}

/** Reset a password using the one-time email captcha. */
export async function resetPasswordByEmailApi(data: PasswordResetParams) {
  return requestClient.post('/api/v1/auth/password-reset', data);
}

/**
 * 刷新accessToken
 */
export async function refreshTokenApi(options?: { silentError?: boolean }) {
  return miniRequestClient.post<RefreshTokenResult>(
    '/api/v1/auth/refresh',
    undefined,
    {
      silentError: options?.silentError,
      withCredentials: true,
    } as any,
  );
}

/** Exchange a short-lived, single-use OAuth2 callback code for a login session. */
export async function exchangeOAuth2CodeApi(data: OAuth2ExchangeParams) {
  return miniRequestClient.post<LoginResult>('/api/v1/oauth2/exchange', data, {
    withCredentials: true,
  });
}

/**
 * 退出登录
 */
export async function logoutApi() {
  return requestClient.post('/api/v1/auth/logout', undefined, {
    withCredentials: true,
  });
}

/**
 * 获取用户权限码
 */
export async function getAccessCodesApi() {
  return requestClient.get<string[]>('/api/v1/auth/codes');
}

/**
 * 获取当前用户在线会话
 */
export async function getMySessionsApi() {
  return requestClient.get<any[]>('/api/v1/auth/sessions');
}

/**
 * 下线当前用户的指定会话
 */
export async function revokeMySessionApi(sessionUuid: string) {
  return requestClient.delete(`/api/v1/auth/sessions/${encodeURIComponent(sessionUuid)}`);
}
