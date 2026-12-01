import { flushPromises, mount } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import ReportDetail from './detail.vue';

const mocks = vi.hoisted(() => ({
  getReportJob: vi.fn(),
  getReportHtml: vi.fn(),
  setTabTitle: vi.fn(),
}));

vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: '12' } }),
  useRouter: () => ({ back: vi.fn(), replace: vi.fn() }),
}));

vi.mock('@vben/common-ui', () => ({
  Page: { template: '<div><slot /></div>' },
}));

vi.mock('@vben/hooks', () => ({
  useTabs: () => ({ setTabTitle: mocks.setTabTitle }),
}));

vi.mock('#/api/reporting', () => ({
  cancelReportJobApi: vi.fn(),
  deleteReportJobApi: vi.fn(),
  downloadReportPdfResponseApi: vi.fn(),
  getReportFileUrl: (id: number) => `/api/v1/reporting/${id}/report.html`,
  getReportHtmlApi: mocks.getReportHtml,
  getReportJobApi: mocks.getReportJob,
  retryReportJobApi: vi.fn(),
}));

vi.mock('antdv-next', () => {
  const container = { template: '<div><slot /></div>' };
  return {
    Alert: { props: ['message'], template: '<div data-testid="alert">{{ message }}</div>' },
    Button: { template: '<button type="button"><slot /></button>' },
    Card: container,
    Empty: container,
    Modal: { confirm: vi.fn() },
    Spin: container,
    Tag: container,
    Tooltip: container,
    message: { error: vi.fn(), loading: vi.fn(), success: vi.fn(), warning: vi.fn() },
  };
});

describe('reporting detail view', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('displays client_org for single_cell_qc jobs', async () => {
    mocks.getReportJob.mockResolvedValue({
      id: 12,
      project_id: 'SC2601050075',
      project_name: '单细胞肺组织项目',
      project_type: 'single_cell_qc',
      client_org: '协和医院',
      client_name: '王老师',
      status: 'cancelled',
      created_time: '2026-11-30 10:00:00',
      single_cell_qc: {
        completed_samples: 1,
        current_sample: null,
        platform: '10x',
        report_no: 'BZ001',
        report_title: '单细胞测序质控报告',
        samples: [],
        species: 'Human',
        stage: 'cancelled',
        total_samples: 3,
      },
    });

    const wrapper = mount(ReportDetail);
    await flushPromises();

    expect(wrapper.text()).toContain('委托单位');
    expect(wrapper.text()).toContain('协和医院');
    expect(wrapper.get('[data-testid="alert"]').text()).toContain('单细胞样本质控结果');
    wrapper.unmount();
  });

  it('uses non-single-cell cancelled copy for omics reports', async () => {
    mocks.getReportJob.mockResolvedValue({
      id: 12,
      project_id: 'REP-001',
      project_name: '蛋白组项目',
      project_type: 'proteomics',
      client_org: '示例研究所',
      client_name: '李老师',
      status: 'cancelled',
      created_time: '2026-11-30 10:00:00',
    });

    const wrapper = mount(ReportDetail);
    await flushPromises();

    const alertText = wrapper.get('[data-testid="alert"]').text();
    expect(alertText).toContain('任务已取消');
    expect(alertText).not.toContain('单细胞');
    wrapper.unmount();
  });
});
