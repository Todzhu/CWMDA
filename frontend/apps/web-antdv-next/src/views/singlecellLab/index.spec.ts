import { flushPromises, mount, type VueWrapper } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { reactive } from 'vue';

const mocks = vi.hoisted(() => ({ connect: vi.fn() }));
const accessStore = reactive<{ accessToken: null | string }>({ accessToken: 'token-a' });
vi.mock('@vben/stores', () => ({ useAccessStore: () => accessStore }));
vi.mock('@vben/common-ui', () => ({ Page: { template: '<div><slot /></div>' } }));
vi.mock('antdv-next', () => ({
  Button: { template: '<button><slot /></button>' },
  Spin: { template: '<span />' },
}));
vi.mock('#/api/singlecell-lab', () => ({ connectSinglecellLab: mocks.connect }));
import SinglecellLab from './index.vue';

let wrapper: VueWrapper | undefined;
beforeEach(() => {
  vi.resetAllMocks();
  accessStore.accessToken = 'token-a';
  mocks.connect.mockResolvedValue({ user_id: 1 });
});
afterEach(() => { wrapper?.unmount(); wrapper = undefined; });

describe('SinglecellLab login bridge', () => {
  it('loads the lab only after creating the authenticated session', async () => {
    let resolve!: (value: { user_id: number }) => void;
    mocks.connect.mockReturnValue(new Promise((done) => { resolve = done; }));
    wrapper = mount(SinglecellLab);
    expect(wrapper.find('iframe').exists()).toBe(false);
    resolve({ user_id: 1 });
    await flushPromises();
    expect(wrapper.get('iframe').attributes('src')).toBe('/singlecell-lab/?embedded=1');
  });

  it('keeps the open design frame when the same user refreshes a token', async () => {
    wrapper = mount(SinglecellLab);
    await flushPromises();
    const frame = wrapper.get('iframe').element;
    accessStore.accessToken = 'token-b';
    await flushPromises();
    expect(mocks.connect).toHaveBeenCalledTimes(2);
    expect(wrapper.get('iframe').element).toBe(frame);
    expect(wrapper.html()).not.toContain('token-b');
  });

  it('recreates the frame when the authenticated user changes', async () => {
    wrapper = mount(SinglecellLab);
    await flushPromises();
    const frame = wrapper.get('iframe').element;
    mocks.connect.mockResolvedValue({ user_id: 2 });
    accessStore.accessToken = 'another-user-token';
    await flushPromises();
    expect(wrapper.get('iframe').element).not.toBe(frame);
  });

  it('reconnects on tab activation without remounting the iframe', async () => {
    wrapper = mount(SinglecellLab, { props: { active: true } });
    await flushPromises();
    const frame = wrapper.get('iframe').element;
    await wrapper.setProps({ active: false });
    await wrapper.setProps({ active: true });
    await flushPromises();
    expect(mocks.connect).toHaveBeenCalledTimes(2);
    expect(wrapper.get('iframe').element).toBe(frame);
  });

  it('removes the frame on logout, including a pending session response', async () => {
    wrapper = mount(SinglecellLab);
    await flushPromises();
    let resolve!: (value: { user_id: number }) => void;
    mocks.connect.mockReturnValue(new Promise((done) => { resolve = done; }));
    accessStore.accessToken = 'token-b';
    await flushPromises();
    accessStore.accessToken = null;
    await flushPromises();
    expect(wrapper.find('iframe').exists()).toBe(false);
    resolve({ user_id: 1 });
    await flushPromises();
    expect(wrapper.find('iframe').exists()).toBe(false);
  });

  it('accepts expiry messages only from the current same-origin iframe', async () => {
    wrapper = mount(SinglecellLab);
    await flushPromises();
    const frame = wrapper.get('iframe').element as HTMLIFrameElement;
    const emit = (origin: string, source: Window | null) => window.dispatchEvent(
      new MessageEvent('message', { origin, source, data: { type: 'singlecell-lab:session-expired' } }),
    );
    emit('https://untrusted.example', frame.contentWindow);
    emit(window.location.origin, window);
    await flushPromises();
    expect(mocks.connect).toHaveBeenCalledTimes(1);
    emit(window.location.origin, frame.contentWindow);
    await flushPromises();
    expect(mocks.connect).toHaveBeenCalledTimes(2);
  });

  it('offers a reconnect after failure without losing an already open frame', async () => {
    wrapper = mount(SinglecellLab);
    await flushPromises();
    const frame = wrapper.get('iframe').element;
    mocks.connect.mockRejectedValueOnce(new Error('offline'));
    accessStore.accessToken = 'token-b';
    await flushPromises();
    expect(wrapper.get('[role="alert"]').text()).toContain('连接失败');
    expect(wrapper.get('iframe').element).toBe(frame);
    await wrapper.get('button').trigger('click');
    await flushPromises();
    expect(wrapper.find('[role="alert"]').exists()).toBe(false);
    expect(wrapper.get('iframe').element).toBe(frame);
  });
});
