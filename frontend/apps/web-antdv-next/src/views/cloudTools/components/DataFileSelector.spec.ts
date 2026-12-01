import { flushPromises, mount } from '@vue/test-utils';

import { afterEach, describe, expect, it, vi } from 'vitest';

import { fetchAuthenticatedText } from '#/api/request';

import DataFileSelector from './DataFileSelector.vue';

const mocks = vi.hoisted(() => ({ success: vi.fn(), warning: vi.fn() }));
vi.mock('@vben/stores', () => ({
  useAccessStore: () => ({ accessToken: 'preview-test' }),
}));
vi.mock('@iconify/vue', () => ({ Icon: { template: '<span />' } }));
vi.mock('#/api/analysis-tools', () => ({
  previewRdsApi: vi.fn(),
  uploadTempFile: vi.fn(),
}));
vi.mock('#/api/my-data', () => ({
  previewMyDataText: vi.fn(),
}));
vi.mock('#/api/request', () => ({
  fetchAuthenticatedBlob: vi.fn(),
  fetchAuthenticatedStream: (url: string) => fetch(url),
  fetchAuthenticatedText: vi.fn(),
}));
vi.mock('./PlatformFileSelector.vue', () => ({
  default: { name: 'PlatformFileSelector', template: '<div />' },
}));
vi.mock('./SpreadsheetPreview.vue', async () => {
  const { defineComponent, onBeforeUnmount } = await import('vue');
  return {
    default: defineComponent({
      name: 'SpreadsheetPreview',
      props: ['data'],
      emits: ['change'],
      setup(props, { expose }) {
        let mounted = true;
        onBeforeUnmount(() => {
          mounted = false;
        });
        expose({ getData: () => (mounted ? props.data : []) });
      },
      template: '<div class="editable-sheet" />',
    }),
  };
});
vi.mock('./FileTablePreview.vue', () => ({
  default: {
    props: ['preview', 'fileName'],
    template:
      '<div class="readonly-preview">{{ preview.headers.join(",") }}</div>',
  },
}));
vi.mock('antdv-next', () => {
  const container = { template: '<div><slot /></div>' };
  return {
    Button: { template: '<button><slot /></button>' },
    Input: { template: '<input />' },
    Space: container,
    Spin: container,
    Table: container,
    TabPane: container,
    Tabs: { ...container, name: 'Tabs' },
    Upload: container,
    message: {
      success: mocks.success,
      warning: mocks.warning,
      loading: vi.fn(),
      error: vi.fn(),
      info: vi.fn(),
    },
  };
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.clearAllMocks();
});

describe('file-mode table previews', () => {
  it('shows legacy .xls rows and column options while submitting the full original file', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValue(
          new Response('cell\tgroup\tcelltype\nc1\tcontrol\tT cell\n'),
        ),
    );
    const wrapper = mount(DataFileSelector, {
      global: { stubs: { 'a-tooltip': true } },
      props: {
        schema: {
          files: [
            {
              key: 'data_input',
              label: '细胞特征数据',
              extensions: ['.xls', '.csv'],
            },
          ],
        },
        exampleData: [
          { key: 'data_input', name: '示例数据', url: '/demo.xls' },
        ],
      },
    });
    try {
      await wrapper.get('.toolbar button').trigger('click');
      await flushPromises();
      expect(wrapper.find('.readonly-preview').text()).toContain(
        'cell,group,celltype',
      );
      expect(wrapper.find('.editable-sheet').exists()).toBe(false);
      expect(wrapper.emitted('headersChange')?.at(-1)).toEqual([
        { data_input: ['cell', 'group', 'celltype'] },
      ]);
      const exposed = wrapper.vm as unknown as {
        getFileContents: () => unknown;
        getFileUrls: () => unknown;
      };
      expect(exposed.getFileContents()).toEqual({});
      expect(exposed.getFileUrls()).toEqual({ data_input: '/demo.xls' });
    } finally {
      wrapper.unmount();
    }
  });

  it('reports a preview failure instead of showing a success toast', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(new Response('unavailable', { status: 503 })),
    );
    const wrapper = mount(DataFileSelector, {
      global: { stubs: { 'a-tooltip': true } },
      props: {
        schema: {
          files: [{ key: 'data_input', extensions: ['.xls', '.csv'] }],
        },
        exampleData: [
          { key: 'data_input', name: '示例数据', url: '/demo.xls' },
        ],
      },
    });
    const error = vi.spyOn(console, 'error').mockImplementation(() => {});
    try {
      await wrapper.get('.toolbar button').trigger('click');
      await flushPromises();
      expect(wrapper.text()).toContain('数据预览读取失败');
      expect(mocks.success).not.toHaveBeenCalled();
      expect(mocks.warning).toHaveBeenCalled();
    } finally {
      wrapper.unmount();
      error.mockRestore();
    }
  });
});

describe('file selection and submission', () => {
  it.each(
    [
      [],
      [{ key: 'reference', name: 'reference.rds', url: '/reference.rds' }],
      [
        { key: 'reference', name: 'reference.rds', url: '/reference.csv' },
        { key: 'spatial', name: 'spatial.h5ad', url: '/spatial.h5ad' },
      ],
    ].map((examples) => ({ examples })),
  )(
    'never offers or fabricates an incomplete binary example',
    async ({ examples }) => {
      const wrapper = mount(DataFileSelector, {
        global: { stubs: { 'a-tooltip': true } },
        props: {
          schema: {
            files: [
              { key: 'reference', extensions: 'rds', required: true },
              { key: 'spatial', extensions: ['.h5ad'], required: true },
            ],
          },
          exampleData: examples,
        },
      });
      try {
        expect(wrapper.find('.toolbar').exists()).toBe(false);
        await wrapper.vm.fillAllExamples();
        expect(wrapper.vm.getFileContents()).toEqual({});
        expect(wrapper.vm.getFileUrls()).toEqual({});
        expect(wrapper.emitted('examplesLoaded')).toBeUndefined();
      } finally {
        wrapper.unmount();
      }
    },
  );

  it('preserves edited cells across tab switches and excludes cleared tables', async () => {
    const wrapper = mount(DataFileSelector, {
      global: { stubs: { 'a-tooltip': true } },
      props: {
        schema: { files: [{ key: 'counts' }, { key: 'groups' }] },
      },
    });
    try {
      wrapper.vm.setFileContents({ counts: 'count\n11', groups: 'group\nA' });
      await flushPromises();
      wrapper
        .getComponent({ name: 'SpreadsheetPreview' })
        .vm.$emit('change', [['count'], ['42']]);
      wrapper
        .getComponent({ name: 'Tabs' })
        .vm.$emit('update:activeKey', 'groups');
      await flushPromises();
      expect(wrapper.vm.getFileContents()).toEqual({
        counts: 'count\n42',
        groups: 'group\nA',
      });
      wrapper.getComponent({ name: 'SpreadsheetPreview' }).vm.$emit('change', [
        ['', ''],
        ['', ' '],
      ]);
      expect(wrapper.vm.getFileContents()).toEqual({ counts: 'count\n42' });
    } finally {
      wrapper.unmount();
    }
  });
});

it('clears a failed replacement instead of sending the previous table or falling back to the new file ID', async () => {
  const wrapper = mount(DataFileSelector, {
    global: { stubs: { 'a-tooltip': true } },
    props: { schema: { files: [{ key: 'counts', required: true }] } },
  });
  const log = vi.spyOn(console, 'error').mockImplementation(() => {});
  try {
    wrapper.vm.setFileContents({ counts: 'old\n123' });
    vi.mocked(fetchAuthenticatedText).mockRejectedValueOnce(
      new Error('read failed'),
    );
    await wrapper.get('.btn-mydata').trigger('click');
    wrapper
      .getComponent({ name: 'PlatformFileSelector' })
      .vm.$emit('select', { name: 'new.csv', id: 23, rawSize: 10 });
    await flushPromises();
    expect(fetchAuthenticatedText).toHaveBeenCalledWith(
      '/api/v1/sys/my-data/download/23',
    );
    expect(wrapper.vm.getFileContents()).toEqual({});
    expect(wrapper.vm.getFileIds()).toEqual({});
  } finally {
    log.mockRestore();
    wrapper.unmount();
  }
});
