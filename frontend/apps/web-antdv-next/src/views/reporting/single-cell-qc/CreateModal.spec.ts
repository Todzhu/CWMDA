import { flushPromises, mount } from '@vue/test-utils';
/* eslint-disable vue/one-component-per-file */
import { nextTick } from 'vue';

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import CreateModal from './CreateModal.vue';

const apiMocks = vi.hoisted(() => ({
  resolveMainProjectInfo: vi.fn(),
  scanSingleCellSamples: vi.fn(),
  searchSingleCellProjects: vi.fn().mockResolvedValue({ items: [] }),
}));

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn() }),
}));

vi.mock('antdv-next', async () => {
  const { defineComponent, h } = await import('vue');
  const passthrough = (name: string) =>
    defineComponent({
      name,
      setup(_props, { slots }) {
        return () => h('div', slots.default?.());
      },
    });
  const Select = defineComponent({
    name: 'ASelect',
    props: {
      searchValue: { default: '', type: String },
    },
    emits: ['change', 'search', 'update:value'],
    setup(props, { emit }) {
      return () =>
        h('input', {
          'data-testid': 'project-select-search',
          onInput: (event: Event) =>
            emit('search', (event.target as HTMLInputElement).value),
          value: props.searchValue,
        });
    },
  });
  return {
    Alert: defineComponent({
      name: 'AAlert',
      props: { message: { default: '', type: String } },
      setup(props) {
        return () => h('div', { 'data-testid': 'alert' }, props.message);
      },
    }),
    Button: passthrough('AButton'),
    DatePicker: passthrough('ADatePicker'),
    Form: passthrough('AForm'),
    FormItem: passthrough('AFormItem'),
    Input: defineComponent({
      name: 'AInput',
      props: { value: { default: '', type: String } },
      setup(props) {
        return () => h('input', { value: props.value });
      },
    }),
    message: { error: vi.fn(), success: vi.fn(), warning: vi.fn() },
    Modal: passthrough('AModal'),
    Select,
    Steps: passthrough('ASteps'),
    Table: passthrough('ATable'),
    Tag: passthrough('ATag'),
    TextArea: passthrough('ATextArea'),
  };
});

vi.mock('#/api/reporting', () => ({
  checkSingleCellReportNoApi: vi.fn(),
  createSingleCellQcJobApi: vi.fn(),
  scanSingleCellSamplesApi: apiMocks.scanSingleCellSamples,
  searchSingleCellProjectsApi: apiMocks.searchSingleCellProjects,
}));

vi.mock('#/api/project-info', () => ({
  resolveMainProjectInfoApi: apiMocks.resolveMainProjectInfo,
}));

describe('single-cell QC project search', () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('binds the typed query back to the searchable select', async () => {
    const wrapper = mount(CreateModal, {
      props: { open: false },
    });
    await wrapper.setProps({ open: true });
    const select = wrapper.getComponent({ name: 'ASelect' });
    select.vm.$emit('search', 'SC260105');
    await nextTick();

    expect(select.props('searchValue')).toBe('SC260105');
    wrapper.unmount();
  });

  it('ignores stale project load responses and localizes conflict field labels', async () => {
    vi.useRealTimers();
    let resolveSlowLims!: (value: any) => void;
    let resolveSlowScan!: (value: any) => void;

    apiMocks.resolveMainProjectInfo
      .mockReturnValueOnce(new Promise((r) => (resolveSlowLims = r)))
      .mockResolvedValueOnce({
        main_project_no: 'SC_NEW',
        matched_count: 2,
        fields: {
          project_name: { value: '新项目', candidates: ['新项目'], conflicted: false },
          client_org: {
            value: '医院A',
            candidates: ['医院A', '医院B'],
            conflicted: true,
          },
          client_name: { value: '李老师', candidates: ['李老师'], conflicted: false },
          species: { value: 'Human', candidates: ['Human'], conflicted: false },
          platform: { value: '10x', candidates: ['10x'], conflicted: false },
        },
      });

    apiMocks.scanSingleCellSamples
      .mockReturnValueOnce(new Promise((r) => (resolveSlowScan = r)))
      .mockResolvedValueOnce({ samples: [], valid_sample_count: 0 });

    const wrapper = mount(CreateModal, { props: { open: true } });
    const select = wrapper.getComponent({ name: 'ASelect' });

    select.vm.$emit('change', 'SC_OLD');
    select.vm.$emit('change', 'SC_NEW');
    await flushPromises();

    // Late response from SC_OLD arrives AFTER SC_NEW already finished
    resolveSlowLims({
      main_project_no: 'SC_OLD',
      matched_count: 1,
      fields: {
        project_name: { value: '旧项目覆盖值', candidates: ['旧项目覆盖值'], conflicted: false },
        client_org: { value: '旧医院', candidates: ['旧医院'], conflicted: false },
      },
    });
    resolveSlowScan({ samples: [], valid_sample_count: 0 });
    await flushPromises();

    const alertTexts = wrapper
      .findAll('[data-testid="alert"]')
      .map((el) => el.text());
    expect(
      alertTexts.some((text) => text.includes('客户单位 在 LIMS 子项目中存在多个值')),
    ).toBe(true);
    expect(alertTexts.some((text) => text.includes('client_org'))).toBe(false);
    expect(wrapper.html()).not.toContain('旧项目覆盖值');
    wrapper.unmount();
  });
});
