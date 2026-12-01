import { flushPromises, mount, type VueWrapper } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const mocks = vi.hoisted(() => ({
  execute: vi.fn(),
  preflight: vi.fn(),
  getTool: vi.fn(),
  query: {} as Record<string, string>,
  inputs: vi.fn(),
  status: vi.fn(),
  push: vi.fn(),
  error: vi.fn(),
  warning: vi.fn(),
  fileUrls: {} as Record<string, string>,
}));
vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: '3' }, query: mocks.query }),
  useRouter: () => ({ push: mocks.push }),
}));
vi.mock('@vben/hooks', () => ({ useTabs: () => ({ setTabTitle: vi.fn() }) }));
vi.mock('@vben/common-ui', () => ({
  Page: { template: '<div><slot /></div>' },
}));
vi.mock('@vben/plugins/echarts', () => ({
  EchartsUI: { template: '<div />' },
  useEcharts: () => ({ renderEcharts: vi.fn() }),
}));
vi.mock('@vben/stores', () => ({ useAccessStore: () => ({}) }));
vi.mock('@iconify/vue', () => ({ Icon: { template: '<span />' } }));
vi.mock('#/api/analysis-tools', () => ({
  cancelTask: vi.fn(),
  downloadAllTaskFiles: vi.fn(),
  executeAnalysisTool: mocks.execute,
  getAnalysisTool: mocks.getTool,
  getTaskFiles: vi.fn(),
  getTaskInputData: mocks.inputs,
  getTaskStatus: mocks.status,
  preflightAnalysisTool: mocks.preflight,
  saveTaskFilesToMyData: vi.fn(),
}));
vi.mock('#/api/request', () => ({
  fetchAuthenticatedBlob: vi.fn(),
}));
vi.mock('#/utils/route-helpers', () => ({
  getAnalysisToolsPath: () => '/analysis-tools',
  getTaskCenterPath: () => '/tasks',
}));
vi.mock('./components/DataFileSelector.vue', () => ({
  default: {
    template: '<div />',
    methods: {
      getFileContents: () => ({ data_input: 'celltype\tgroup\nT\tA' }),
      getFileUrls: () => mocks.fileUrls,
      getFileIds: () => ({}),
      getProvidedKeys: () => ['missing'],
    },
  },
}));
vi.mock('./components/DynamicForm.vue', () => ({
  default: {
    template: `<button class="test-submit" @click="$emit('submit')">提交分析</button>`,
  },
}));
vi.mock('./components/ResultRenderer.vue', () => ({
  default: { template: '<div class="test-result">Previous result</div>' },
}));
vi.mock('antdv-next', () => {
  const container = { template: '<div><slot /></div>' };
  return {
    Button: { template: '<button><slot /></button>' },
    Space: container,
    Spin: container,
    TabPane: container,
    Tabs: container,
    Typography: { ...container, Title: container, Paragraph: container },
    message: {
      error: mocks.error,
      success: vi.fn(),
      warning: mocks.warning,
      loading: vi.fn(),
      destroy: vi.fn(),
    },
  };
});
import ToolDetail from './detail.vue';

let wrapper: VueWrapper | undefined;
beforeEach(() => {
  vi.resetAllMocks();
  mocks.query = {};
  mocks.fileUrls = {};
  vi.spyOn(console, 'error').mockImplementation(() => {});
  mocks.getTool.mockResolvedValue({
    id: 3,
    title: 'ROE',
    input_schema: { files: [] },
    param_schema: {
      properties: { celltype: { type: 'string', default: 'celltype' } },
    },
    output_config: { outputs: [{ key: 'plot', path: 'ROE.png' }] },
  });
});
afterEach(() => {
  wrapper?.unmount();
  wrapper = undefined;
  vi.restoreAllMocks();
});

describe('analysis request errors', () => {
  it('blocks a knockout submission when target expression does not meet the threshold', async () => {
    mocks.fileUrls = { input: '/example.rds' };
    mocks.getTool.mockResolvedValue({
      id: 2, title: 'scTenifoldKnk',
      script_path: 'scRNA/scTenifoldKnk/scripts/scTenifoldKnk.R',
      input_schema: { files: [] },
      param_schema: { properties: { ko_gene: { type: 'string', default: 'MMP17' }, min_cells: { type: 'integer', default: 10 } } },
    });
    mocks.preflight.mockResolvedValue({ passed: false, code: 'insufficient_expression', message: 'MMP17：5/595，至少需要10', suggestions: [], warnings: [] });
    wrapper = mount(ToolDetail);
    await flushPromises();
    await wrapper.get('.test-submit').trigger('click');
    await flushPromises();
    expect(wrapper.find('.knockout-check').exists()).toBe(false);
    expect(mocks.preflight).toHaveBeenCalledTimes(1);
    expect(mocks.execute).not.toHaveBeenCalled();
    expect(mocks.warning).toHaveBeenCalledWith('MMP17：5/595，至少需要10');
  });

  it('preserves a backend submission error after a previous successful task', async () => {
    mocks.execute.mockResolvedValueOnce({ task_id: 9, is_long_running: false });
    mocks.status.mockResolvedValueOnce({
      status: 'completed',
      output_dir: '/result',
    });
    wrapper = mount(ToolDetail);
    await flushPromises();
    await wrapper.get('.test-submit').trigger('click');
    await flushPromises();
    expect(wrapper.find('.test-result').exists()).toBe(true);

    mocks.execute.mockRejectedValueOnce({
      code: 413,
      msg: '请求体超过大小限制',
    });
    await wrapper.get('.test-submit').trigger('click');
    await flushPromises();

    expect(wrapper.get('.error-title').text()).toBe('提交失败');
    expect(wrapper.get('.error-desc').text()).toBe('请求体超过大小限制');
    expect(mocks.error).toHaveBeenLastCalledWith('请求体超过大小限制');
    expect(wrapper.find('.test-result').exists()).toBe(false);
    expect(wrapper.find('.empty-state').exists()).toBe(false);
    expect(mocks.status).toHaveBeenCalledTimes(1);
  });

  it('keeps a submitted task when status lookup fails and offers the task center instead of resubmission', async () => {
    mocks.execute.mockResolvedValueOnce({
      task_id: 42,
      is_long_running: false,
    });
    mocks.status.mockRejectedValueOnce({
      detail: ['invalid'],
      message: '状态服务暂时不可用',
    });
    wrapper = mount(ToolDetail);
    await flushPromises();
    await wrapper.get('.test-submit').trigger('click');
    await flushPromises();

    expect(wrapper.get('.error-title').text()).toBe('查询任务状态失败');
    expect(wrapper.get('.error-desc').text()).toBe('状态服务暂时不可用');
    expect(wrapper.get('.error-state').text()).toContain('任务 42 已提交');
    expect(wrapper.get('.error-state button').text()).toBe('我的任务');
    await wrapper.get('.error-state button').trigger('click');
    expect(mocks.push).toHaveBeenCalledWith('/tasks');
    expect(mocks.execute).toHaveBeenCalledTimes(1);
  });
});

it('rejects a historical task belonging to a different tool', async () => {
  mocks.query = { task_id: '19', task_name: 'Other tool result' };
  mocks.status.mockResolvedValue({ id: 19, tool_id: 9, status: 'completed' });
  wrapper = mount(ToolDetail);
  await flushPromises();
  expect(mocks.status).toHaveBeenCalledWith(19);
  expect(mocks.error).toHaveBeenCalledWith('任务与当前工具不匹配');
  expect(mocks.inputs).not.toHaveBeenCalled();
  expect(wrapper.find('.test-result').exists()).toBe(false);
});

it('checks required inputs against what will actually be submitted', async () => {
  mocks.getTool.mockResolvedValue({
    id: 3, title: 'RCTD', input_schema: { files: [{ key: 'missing', required: true }] },
  });
  wrapper = mount(ToolDetail);
  await flushPromises();
  await wrapper.get('.test-submit').trigger('click');
  await flushPromises();
  expect(mocks.execute).not.toHaveBeenCalled();
});
