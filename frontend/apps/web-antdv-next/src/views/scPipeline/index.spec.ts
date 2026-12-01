import { flushPromises, mount, type VueWrapper } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

const mocks = vi.hoisted(() => ({ list: vi.fn(), push: vi.fn(), setTabTitle: vi.fn() }));
vi.mock('vue-router', () => ({ useRouter: () => ({ push: mocks.push }) }));
vi.mock('@vben/hooks', () => ({ useTabs: () => ({ setTabTitle: mocks.setTabTitle }) }));
vi.mock('@vben/common-ui', () => ({ Page: { template: '<div><slot /></div>' } }));
vi.mock('@iconify/vue', () => ({ Icon: { template: '<span />' } }));
vi.mock('#/api/project-info', () => ({ resolveProjectInfoApi: vi.fn() }));
vi.mock('#/api/sc-pipeline', () => ({
  createPipelineApi: vi.fn(),
  deletePipelineApi: vi.fn(),
  listPipelinePageApi: mocks.list,
  listSourceProjectsApi: vi.fn(),
  updatePipelineApi: vi.fn(),
}));
vi.mock('antdv-next', () => {
  const container = { template: '<div><slot /></div>' };
  return {
    Button: { template: '<button><slot /></button>' },
    Form: container,
    FormItem: container,
    Input: container,
    message: { error: vi.fn(), success: vi.fn() },
    Modal: {
      props: ['open'],
      template: '<div v-if="open" role="dialog"><slot /></div>',
    },
    Progress: container,
    Select: container,
    Spin: container,
    Table: {
      name: 'PipelineTable',
      props: ['dataSource', 'pagination'],
      template: `<div><template v-for="record in dataSource" :key="record.id">
        <slot name="bodyCell" :column="{ key: 'name' }" :record="record" />
      </template></div>`,
    },
    Tag: container,
    TextArea: container,
    Typography: { Text: container },
  };
});
import PipelineList from './index.vue';

let wrapper: VueWrapper | undefined;
beforeEach(() => {
  vi.resetAllMocks();
  mocks.list.mockResolvedValue({ items: [{
    id: 42,
    name: 'Test pipeline',
    species: 'human',
    status: 'running',
    current_step: 0,
    steps: [{ step_type: 'data_import', status: 'completed' }],
    created_at: '2026-10-09T00:00:00Z',
    updated_at: '2026-10-09T00:00:00Z',
  }], total: 1, page: 1, page_size: 20 });
});
afterEach(() => { wrapper?.unmount(); wrapper = undefined; });

describe('single-cell project detail navigation', () => {
  it('requests the selected page from the server', async () => {
    wrapper = mount(PipelineList);
    await flushPromises();
    expect(mocks.list).toHaveBeenLastCalledWith(expect.objectContaining({ page: 1, page_size: 20 }));
    wrapper.findComponent({ name: 'PipelineTable' }).props('pagination').onChange(2, 50);
    await flushPromises();
    expect(mocks.list).toHaveBeenLastCalledWith(expect.objectContaining({ page: 2, page_size: 50 }));
  });
  it.each([
    ['a new workspace', undefined],
    ['an already active workspace', { type: 16 }],
  ])('closes the detail modal when continuing to %s', async (_name, navigationResult) => {
    mocks.push.mockResolvedValue(navigationResult);
    wrapper = mount(PipelineList);
    await flushPromises();

    await wrapper.get('.project-name-button').trigger('click');
    expect(wrapper.find('[role="dialog"]').exists()).toBe(true);
    const continueButton = wrapper.get('.detail-actions button');
    expect(continueButton.text()).toContain('继续分析');
    await continueButton.trigger('click');
    await flushPromises();

    expect(mocks.push).toHaveBeenCalledWith({
      name: 'ScPipelineDetail',
      params: { id: '42' },
      query: { pageKey: 'sc-pipeline-42' },
    });
    // The cached list stays mounted after navigation, so its modal must close explicitly.
    expect(wrapper.find('[role="dialog"]').exists()).toBe(false);
    expect(wrapper.find('.project-name-button').exists()).toBe(true);
  });
});
