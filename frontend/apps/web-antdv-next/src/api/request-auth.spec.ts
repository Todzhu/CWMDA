import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const state = vi.hoisted(() => ({
  accessSessionUuid: 'sess-1',
  accessToken: 'expired-token',
  refreshResp: { access_token: 'fresh-token', session_uuid: 'sess-2' },
}));

const refreshTokenApi = vi.hoisted(() => vi.fn());

vi.mock('@vben/hooks', () => ({ useAppConfig: () => ({ apiURL: '' }) }));
vi.mock('@vben/preferences', () => ({
  preferences: {
    app: {
      enableRefreshToken: true,
      locale: 'zh-CN',
      loginExpiredMode: 'page',
    },
  },
}));
vi.mock('@vben/request', () => ({
  RequestClient: class {
    addRequestInterceptor() {}
    addResponseInterceptor() {}
    get = vi.fn();
    post = vi.fn();
  },
  authenticateResponseInterceptor: vi.fn(),
  defaultResponseInterceptor: vi.fn(),
  errorMessageResponseInterceptor: vi.fn(),
}));
vi.mock('@vben/stores', () => ({
  useAccessStore: () => ({
    get accessToken() {
      return state.accessToken;
    },
    setAccessToken(token: string) {
      state.accessToken = token;
    },
    setAccessSessionUuid(uuid: string) {
      state.accessSessionUuid = uuid;
    },
  }),
}));
vi.mock('antdv-next', () => ({ message: { error: vi.fn() } }));
vi.mock('#/store', () => ({ useAuthStore: () => ({ logout: vi.fn() }) }));
vi.mock('./core', () => ({ refreshTokenApi }));

import { fetchAuthenticatedStream, refreshAccessToken } from './request';

describe('authenticated streaming fetch & single-flight refresh', () => {
  beforeEach(() => {
    state.accessToken = 'expired-token';
    state.accessSessionUuid = 'sess-1';
    refreshTokenApi.mockReset();
    refreshTokenApi.mockResolvedValue(state.refreshResp);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it('retries once with refreshed Bearer token when initial stream request returns 401', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(new Response('unauthorized', { status: 401 }))
      .mockResolvedValueOnce(new Response('col1,col2\n1,2\n', { status: 200 }));
    vi.stubGlobal('fetch', fetchMock);

    const resp = await fetchAuthenticatedStream('/api/v1/demo.csv');
    expect(resp.status).toBe(200);
    expect(refreshTokenApi).toHaveBeenCalledTimes(1);
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(fetchMock.mock.calls[0]![1].headers).toEqual({
      Authorization: 'Bearer expired-token',
    });
    expect(fetchMock.mock.calls[1]![1].headers).toEqual({
      Authorization: 'Bearer fresh-token',
    });
  });

  it('deduplicates concurrent refreshAccessToken calls (single-flight)', async () => {
    const [t1, t2] = await Promise.all([
      refreshAccessToken(),
      refreshAccessToken(),
    ]);
    expect(t1).toBe('fresh-token');
    expect(t2).toBe('fresh-token');
    expect(refreshTokenApi).toHaveBeenCalledTimes(1);
  });
});
