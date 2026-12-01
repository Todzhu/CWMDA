import { flushPromises, mount } from '@vue/test-utils';
import { beforeEach, describe, expect, it, vi } from 'vitest';

import ProjectInfoView from './index.vue';

const userStoreState = vi.hoisted(() => ({
  userInfo: { is_superuser: false } as { is_superuser?: boolean },
}));

const apiMocks = vi.hoisted(() => ({
  getSyncStatus: vi.fn(),
  listProjects: vi.fn(),
  listSecondLevelCodes: vi.fn(),
  syncProjects: vi.fn(),
}));

vi.mock('@vben/common-ui', () => ({
  Page: { template: '<div><slot /></div>' },
}));

vi.mock('@vben/stores', () => ({
  useUserStore: () => userStoreState,
}));

vi.mock('#/api/project-info', () => ({
  getProjectInfoSyncStatusApi: apiMocks.getSyncStatus,
  listProjectInfoApi: apiMocks.listProjects,
  listProjectInfoSecondLevelCodesApi: apiMocks.listSecondLevelCodes,
  syncProjectInfoApi: apiMocks.syncProjects,
}));

vi.mock('antdv-next', () => {
  const container = { template: '<div><slot /><slot name="title" /><slot name="extra" /></div>' };
  return {
    Alert: { props: ['message'], template: '<div data-testid="sync-alert">{{ message }}</div>' },
    Button: { template: '<button type="button"><slot /></button>' },
    Card: container,
    Drawer: container,
    Form: container,
    FormItem: container,
    Input: { props: ['value'], template: '<input />' },
    Select: { props: ['options', 'value'], template: '<div />' },
    Space: container,
    Table: container,
    Tag: { template: '<span data-testid="tag"><slot /></span>' },
    message: { error: vi.fn(), loading: vi.fn(), success: vi.fn() },
  };
});

describe('projectInfo view', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    apiMocks.listProjects.mockResolvedValue({ items: [], page: 1, size: 20, total: 0 });
    apiMocks.listSecondLevelCodes.mockResolvedValue({ items: [] });
    apiMocks.getSyncStatus.mockResolvedValue({
      cached_total: 428,
      last_sync_error: 'LIMS 鉴权失败',
      last_sync_finished_at: '2026-11-29 22:00:00',
      last_sync_status: 'failed',
      last_sync_synced: 0,
    });
  });

  it('hides sync button for non-superuser, displays real cached_total and error banner', async () => {
    userStoreState.userInfo = { is_superuser: false };
    const wrapper = mount(ProjectInfoView);
    await flushPromises();

    expect(wrapper.text()).not.toContain('同步数据');
    expect(wrapper.text()).toContain('本地缓存 428 条');
    expect(wrapper.get('[data-testid="sync-alert"]').text()).toContain('LIMS 鉴权失败');
    wrapper.unmount();
  });

  it('shows sync button for superuser', async () => {
    userStoreState.userInfo = { is_superuser: true };
    const wrapper = mount(ProjectInfoView);
    await flushPromises();

    expect(wrapper.text()).toContain('同步数据');
    wrapper.unmount();
  });
});
