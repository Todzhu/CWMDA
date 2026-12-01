import { flushPromises, mount } from '@vue/test-utils';
import { beforeEach, expect, it, vi } from 'vitest';
import { reactive } from 'vue';

import TaskDetail from './TaskDetail.vue';

const route = reactive({ params: { taskId: '19' } });
const api = vi.hoisted(() => ({ cancel: vi.fn(), status: vi.fn(), files: vi.fn(), blob: vi.fn() }));
vi.mock('vue-router', () => ({
  useRoute: () => route,
  useRouter: () => ({}),
}));
vi.mock('#/api/analysis-tools', () => ({
  cancelTask: api.cancel,
  downloadAllTaskFiles: vi.fn(),
  getTaskFiles: api.files,
  getTaskFileUrl: (id: number, name: string) => `/task/${id}/${name}`,
  getTaskStatus: api.status,
  saveTaskFilesToMyData: vi.fn(),
}));
vi.mock('#/api/request', () => ({ fetchAuthenticatedBlob: api.blob }));
vi.mock('@vben/stores', () => ({ useAccessStore: () => ({}) }));
vi.mock('@vben/common-ui', () => ({ Page: { template: '<div><slot /></div>' } }));
vi.mock('@iconify/vue', () => ({ Icon: { template: '<span />' } }));
vi.mock('antdv-next', () => {
  const container = { template: '<div><slot /></div>' };
  return {
    Button: container, Card: container, Empty: container, Image: container,
    Segmented: container, Space: container, Spin: container, Table: container,
    Tag: container, Tooltip: container, message: { success: vi.fn(), error: vi.fn() },
    Badge: { props: ['text'], template: '<span>{{ text }}</span>' },
    Popconfirm: { template: '<button @click="$emit(\'confirm\')"><slot /></button>' },
    Descriptions: { props: ['items'], template: '<div>{{ items[0].children }}</div>' },
  };
});

beforeEach(() => {
  vi.resetAllMocks();
  route.params.taskId = '19';
  api.files.mockResolvedValue([]);
});

it('preserves task details while a cancellation is being confirmed', async () => {
  const task = { id: 19, task_name: '测试任务', tool_name: 'PCA', status: 'running' };
  api.status.mockResolvedValueOnce(task);
  api.cancel.mockResolvedValueOnce({ id: 19, status: 'cancelling' });
  let finish!: (value: typeof task) => void;
  api.status.mockReturnValueOnce(new Promise<typeof task>((resolve) => { finish = resolve; }));
  const wrapper = mount(TaskDetail);
  try {
    await flushPromises();
    await wrapper.get('button').trigger('click');
    await flushPromises();
    expect(api.cancel).toHaveBeenCalledWith(19);
    expect(wrapper.text()).toContain('取消中');
    expect(wrapper.text()).toContain('测试任务');
    expect(wrapper.text()).toContain('PCA');
    finish({ ...task, status: 'cancelled' });
    await flushPromises();
    expect(wrapper.text()).toContain('已取消');
    expect(wrapper.text()).toContain('PCA');
  } finally {
    wrapper.unmount();
  }
});

it('keeps status, files and actions on the selected task after navigation', async () => {
  let releaseFiles!: (files: unknown[]) => void;
  const oldFiles = new Promise((resolve) => { releaseFiles = resolve; });
  api.files.mockReturnValueOnce(oldFiles);
  api.status.mockImplementation(async (id: number) => ({
    id, status: 'running', task_name: `task-${id}`,
  }));
  const wrapper = mount(TaskDetail);
  try {
    await flushPromises();
    expect(api.files).toHaveBeenCalledWith(19);
    route.params.taskId = '20';
    await flushPromises();
    releaseFiles([{ name: 'stale-result.csv', type: 'table', size: 10 }]);
    await flushPromises();
    expect(wrapper.text()).toContain('task-20');
    expect(wrapper.text()).not.toContain('stale-result.csv');
    api.cancel.mockResolvedValue({ id: 20, status: 'cancelled' });
    await wrapper.get('button').trigger('click');
    expect(api.cancel).toHaveBeenCalledWith(20);
  } finally {
    wrapper.unmount();
  }
});

it('discards delayed status from a previous visit to the same task', async () => {
  let release!: (value: unknown) => void;
  api.status.mockReturnValueOnce(new Promise((resolve) => { release = resolve; }));
  api.status.mockImplementation(async (id: number) => ({ id, status: 'completed', task_name: `fresh-${id}` }));
  const wrapper = mount(TaskDetail);
  try {
    route.params.taskId = '20';
    await flushPromises();
    route.params.taskId = '19';
    await flushPromises();
    release({ id: 19, status: 'running', task_name: 'stale' });
    await flushPromises();
    expect(wrapper.text()).toContain('fresh-19');
    expect(wrapper.text()).not.toContain('stale');
    expect(api.files.mock.calls).toEqual([[20], [19]]);
  } finally {
    wrapper.unmount();
  }
});

it('polls queued and running tasks, reloads final files and stops on completion', async () => {
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] });
  for (const status of ['pending', 'running', 'completed']) {
    api.status.mockResolvedValueOnce({ id: 19, status, task_name: 'report' });
  }
  api.files.mockResolvedValueOnce([]).mockResolvedValueOnce([{ name: 'result.csv', type: 'table', size: 10 }]);
  const wrapper = mount(TaskDetail);
  try {
    await flushPromises();
    expect(wrapper.text()).toContain('等待中');
    await vi.advanceTimersByTimeAsync(3000);
    expect(wrapper.text()).toContain('运行中');
    await vi.advanceTimersByTimeAsync(3000);
    expect(wrapper.text()).toContain('result.csv');
    expect(wrapper.text()).toContain('已完成');
    await vi.advanceTimersByTimeAsync(9000);
    expect(api.status).toHaveBeenCalledTimes(3);
    expect(api.files.mock.calls).toEqual([[19], [19]]);
  } finally {
    wrapper.unmount();
    vi.useRealTimers();
  }
});

it('ignores an old thumbnail with the same filename as the new task', async () => {
  let releaseBlob!: (blob: Blob) => void;
  api.blob.mockReturnValueOnce(new Promise((resolve) => { releaseBlob = resolve; }));
  api.blob.mockResolvedValueOnce(new Blob(['new']));
  api.status.mockImplementation(async (id: number) => ({ id, status: 'completed' }));
  api.files.mockResolvedValue([{ name: 'plot.png', type: 'image', size: 24 }]);
  const create = vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:new');
  const revoke = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {});
  const wrapper = mount(TaskDetail);
  try {
    await flushPromises();
    route.params.taskId = '20';
    await flushPromises();
    releaseBlob(new Blob(['old']));
    await flushPromises();
    expect(api.blob.mock.calls).toEqual([['/task/19/plot.png'], ['/task/20/plot.png']]);
    expect(create).toHaveBeenCalledTimes(1);
    expect(wrapper.get('img').attributes('src')).toBe('blob:new');
    wrapper.unmount();
    expect(revoke).toHaveBeenCalledWith('blob:new');
  } finally {
    if (wrapper.exists()) wrapper.unmount();
    create.mockRestore();
    revoke.mockRestore();
  }
});
