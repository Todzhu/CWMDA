import { describe, expect, it, vi } from 'vitest';

vi.mock('@vben/constants', () => ({ LOGIN_PATH: '/auth/login' }));
vi.mock('@vben/preferences', () => ({
  preferences: { app: { defaultHomePath: '/analytics' } },
}));
vi.mock('#/locales', () => ({ $t: (key: string) => key }));

import { coreRoutes, fallbackNotFoundRoute } from './core';

describe('core routes after retiring the agent workspace', () => {
  it('keeps authentication and the fallback without standalone agent routes', () => {
    expect(coreRoutes.map((route) => route.path)).toEqual(['/', '/auth']);
    expect(
      coreRoutes
        .find((route) => route.path === '/auth')
        ?.children?.map((route) => route.path),
    ).toContain('login');
    expect(fallbackNotFoundRoute.name).toBe('FallbackNotFound');
  });
});
