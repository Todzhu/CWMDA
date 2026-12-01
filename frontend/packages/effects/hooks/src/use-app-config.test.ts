import { afterEach, describe, expect, it } from 'vitest';

import { useAppConfig } from './use-app-config';

const originalConfig = window._VBEN_ADMIN_PRO_APP_CONF_;
afterEach(() => {
  window._VBEN_ADMIN_PRO_APP_CONF_ = originalConfig;
});

describe('application API address', () => {
  it('uses same-origin requests when the API URL is omitted', () => {
    window._VBEN_ADMIN_PRO_APP_CONF_ = {} as typeof originalConfig;
    expect(useAppConfig({}, true).apiURL).toBe('');
    expect(useAppConfig({}, false).apiURL).toBe('');
  });

  it('preserves configured prefixes and absolute API URLs', () => {
    for (const url of ['', '/backend', 'https://api.example.com']) {
      const config = { VITE_GLOB_API_URL: url };
      window._VBEN_ADMIN_PRO_APP_CONF_ = config as typeof originalConfig;
      expect(useAppConfig({}, true).apiURL).toBe(url);
      expect(useAppConfig(config, false).apiURL).toBe(url);
    }
  });
});
