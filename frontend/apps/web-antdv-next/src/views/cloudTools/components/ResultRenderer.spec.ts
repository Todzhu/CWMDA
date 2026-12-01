import { flushPromises, mount, type VueWrapper } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const mocks = vi.hoisted(() => ({
  fetchAuthenticatedBlob: vi.fn(),
  fetchAuthenticatedJson: vi.fn(),
  fetchAuthenticatedText: vi.fn(),
  getTaskFiles: vi.fn(),
  createObjectURL: vi.fn(),
  revokeObjectURL: vi.fn(),
}));
vi.mock('@vben/plugins/echarts', () => ({
  EchartsUI: { template: '<div />' },
  useEcharts: () => ({ renderEcharts: vi.fn() }),
}));
vi.mock('@iconify/vue', () => ({ Icon: { template: '<span />' } }));
vi.mock('#/api/analysis-tools', () => ({
  getTaskFiles: mocks.getTaskFiles,
  getTaskFileUrl: (id: number, path: string) =>
    `/api/v1/sys/analysis-tools/tasks/${id}/files/${path}`,
}));
vi.mock('#/api/request', () => ({
  fetchAuthenticatedBlob: mocks.fetchAuthenticatedBlob,
  fetchAuthenticatedJson: mocks.fetchAuthenticatedJson,
  fetchAuthenticatedText: mocks.fetchAuthenticatedText,
}));
vi.mock('antdv-next', () => {
  const container = { template: '<div><slot /></div>' };
  return {
    Button: { template: '<button><slot /></button>' },
    Empty: container,
    Space: container,
    Spin: container,
    Table: container,
    Tabs: container,
    TabPane: {
      props: ['tab'],
      template: '<div class="mock-tab-pane" :data-tab="tab"><slot /></div>',
    },
    message: { error: vi.fn() },
  };
});
import ResultRenderer from './ResultRenderer.vue';

const config = {
  outputs: [
    { key: 'umap', path: 'potency.png', type: 'image' as const, title: 'UMAP' },
  ],
};
let wrapper: VueWrapper | undefined;

beforeEach(() => {
  vi.resetAllMocks();
  mocks.getTaskFiles.mockResolvedValue([{ name: 'potency.png' }]);
  vi.spyOn(console, 'error').mockImplementation(() => {});
  vi.stubGlobal(
    'URL',
    class extends URL {
      static override createObjectURL = mocks.createObjectURL;
      static override revokeObjectURL = mocks.revokeObjectURL;
    },
  );
});
afterEach(() => {
  wrapper?.unmount();
  wrapper = undefined;
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe('analysis tool result images', () => {
  it('loads a same-origin image via authenticated requestClient and releases its URL on unmount', async () => {
    const blob = new Blob(['png'], { type: 'image/png' });
    mocks.fetchAuthenticatedBlob.mockResolvedValue(blob);
    mocks.createObjectURL.mockReturnValue('blob:umap');
    wrapper = mount(ResultRenderer, { props: { config, taskId: '34' } });
    await flushPromises();
    expect(mocks.fetchAuthenticatedBlob).toHaveBeenCalledWith(
      '/api/v1/sys/analysis-tools/tasks/34/files/potency.png',
      { silentError: true },
    );
    expect(mocks.createObjectURL).toHaveBeenCalledWith(blob);
    expect(wrapper.get('.result-image').attributes('src')).toBe('blob:umap');
    wrapper.unmount();
    wrapper = undefined;
    expect(mocks.revokeObjectURL).toHaveBeenCalledWith('blob:umap');
  });

  it.each(['text/html', 'application/json'])(
    'shows an error for a 200 %s response instead of a broken image',
    async (type) => {
      mocks.fetchAuthenticatedBlob.mockResolvedValue(
        new Blob(['not an image'], { type }),
      );
      wrapper = mount(ResultRenderer, { props: { config, taskId: '34' } });
      await flushPromises();
      expect(mocks.createObjectURL).not.toHaveBeenCalled();
      expect(wrapper.find('.result-image').exists()).toBe(false);
      expect(wrapper.get('.error-state').text()).toContain('服务器未返回图片');
    },
  );

  it('shows decoding failures, revokes the invalid URL, and lets the user retry', async () => {
    mocks.fetchAuthenticatedBlob.mockResolvedValue(
      new Blob(['png'], { type: 'image/png' }),
    );
    mocks.createObjectURL
      .mockReturnValueOnce('blob:broken')
      .mockReturnValueOnce('blob:retried');
    wrapper = mount(ResultRenderer, { props: { config, taskId: '34' } });
    await flushPromises();
    await wrapper.get('.result-image').trigger('error');
    expect(wrapper.find('.result-image').exists()).toBe(false);
    expect(wrapper.get('.error-state').text()).toContain('图片无法解码');
    expect(mocks.revokeObjectURL).toHaveBeenCalledWith('blob:broken');
    await wrapper.get('.error-state button').trigger('click');
    await flushPromises();
    expect(wrapper.get('.result-image').attributes('src')).toBe('blob:retried');
    expect(mocks.fetchAuthenticatedBlob).toHaveBeenCalledTimes(2);
  });

  it('ignores a late image body from a previous task', async () => {
    let resolve!: (blob: Blob) => void;
    const pending = new Promise<Blob>((done) => {
      resolve = done;
    });
    mocks.fetchAuthenticatedBlob.mockReturnValueOnce(pending);
    mocks.fetchAuthenticatedBlob.mockResolvedValueOnce(
      new Blob(['new'], { type: 'image/png' }),
    );
    mocks.createObjectURL.mockReturnValue('blob:new');
    wrapper = mount(ResultRenderer, { props: { config, taskId: '34' } });
    await flushPromises();
    await wrapper.setProps({ taskId: '35' });
    await flushPromises();
    resolve(new Blob(['old'], { type: 'image/png' }));
    await flushPromises();
    expect(wrapper.get('.result-image').attributes('src')).toBe('blob:new');
    expect(mocks.createObjectURL).toHaveBeenCalledTimes(1);
  });

  it('does not fetch optional absent outputs or download binary objects until clicked', async () => {
    mocks.getTaskFiles.mockResolvedValue([{ name: 'object.rds' }]);
    wrapper = mount(ResultRenderer, {
      props: {
        taskId: '34',
        config: {
          outputs: [
            { key: 'beam', path: 'beam.png', type: 'image' },
            { key: 'rds', path: 'object.rds', type: 'file', title: 'Object' },
          ],
        },
      },
    });
    await flushPromises();
    expect(mocks.fetchAuthenticatedBlob).not.toHaveBeenCalled();
    mocks.fetchAuthenticatedBlob.mockResolvedValue(new Blob(['rds']));
    mocks.createObjectURL.mockReturnValue('blob:download');
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {});
    await wrapper.get('.download-container button').trigger('click');
    await flushPromises();
    expect(mocks.fetchAuthenticatedBlob).toHaveBeenCalledWith(
      '/api/v1/sys/analysis-tools/tasks/34/files/object.rds',
    );
  });

  it('hides outputs configured with visible: false from result tabs', async () => {
    mocks.getTaskFiles.mockResolvedValue([
      { name: 'ROE.png' },
      { name: 'ROE.csv' },
      { name: 'observed_counts.csv' },
      { name: 'effective_parameters.json' },
    ]);
    mocks.fetchAuthenticatedBlob.mockResolvedValue(
      new Blob(['png'], { type: 'image/png' }),
    );
    mocks.createObjectURL.mockReturnValue('blob:roe');

    wrapper = mount(ResultRenderer, {
      props: {
        taskId: '34',
        config: {
          outputs: [
            { key: 'png', path: 'ROE.png', type: 'image', title: 'ROE 热图 (PNG)' },
            { key: 'table', path: 'ROE.csv', type: 'table', title: 'ROE 数据表' },
            {
              key: 'observed',
              path: 'observed_counts.csv',
              type: 'table',
              title: '纳入细胞计数',
              visible: false,
            },
            {
              key: 'effective_parameters',
              path: 'effective_parameters.json',
              type: 'download',
              title: '实际参数',
              visible: false,
            },
          ],
        },
      },
    });
    await flushPromises();

    const renderedTabs = wrapper
      .findAll('.mock-tab-pane')
      .map((pane) => pane.attributes('data-tab'));
    expect(renderedTabs).toEqual(['ROE 热图 (PNG)', 'ROE 数据表']);
    expect(mocks.fetchAuthenticatedText).not.toHaveBeenCalled();
  });
});
