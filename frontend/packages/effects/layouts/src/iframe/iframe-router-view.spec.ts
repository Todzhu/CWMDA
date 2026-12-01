import { flushPromises, mount, type VueWrapper } from '@vue/test-utils';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { defineComponent, h, onMounted, reactive } from 'vue';

import { IFRAME_COMPONENTS_KEY } from './iframe-components';

const source = '/singlecell-lab/?embedded=1';
const tab = { name: 'SinglecellLab', fullPath: '/analysis/singlecell-lab', meta: { iframeSrc: source, keepAlive: true } };
const route = reactive({ ...tab });
const store = reactive({ getTabs: [{ ...tab }], renderRouteView: true });
const preferences = reactive({ tabbar: { enable: true } });
vi.mock('vue-router', () => ({ useRoute: () => route }));
vi.mock('@vben/stores', () => ({ useTabbarStore: () => store }));
vi.mock('@vben/preferences', () => ({ get preferences() { return preferences; } }));
vi.mock('@vben-core/shadcn-ui', () => ({ VbenSpinner: { template: '<span />' } }));
import IFrameRouterView from './iframe-router-view.vue';

let wrapper: VueWrapper | undefined;
beforeEach(() => {
  Object.assign(route, tab);
  store.getTabs = [{ ...tab, meta: { ...tab.meta, keepAlive: true } }];
  store.renderRouteView = true;
  preferences.tabbar.enable = true;
});
afterEach(() => { wrapper?.unmount(); wrapper = undefined; });

describe('persistent iframe containers', () => {
  it('keeps the authenticated iframe connected while switching system tabs', async () => {
    const mounted = vi.fn();
    const LabContainer = defineComponent({
      props: ['active'],
      setup() { onMounted(mounted); return () => h('iframe', { title: 'authenticated lab', src: 'about:blank' }); },
    });
    wrapper = mount(IFrameRouterView, {
      attachTo: document.body,
      global: { provide: { [IFRAME_COMPONENTS_KEY as symbol]: { [source]: LabContainer } } },
    });
    const frame = wrapper.get('iframe').element;
    route.name = 'AnalysisTools';
    await flushPromises();
    expect(frame.isConnected).toBe(true);
    expect(wrapper.get('iframe').isVisible()).toBe(false);
    expect(wrapper.findComponent(LabContainer).props('active')).toBe(false);
    route.name = 'SinglecellLab';
    await flushPromises();
    expect(wrapper.get('iframe').element).toBe(frame);
    expect(wrapper.get('iframe').isVisible()).toBe(true);
    expect(mounted).toHaveBeenCalledTimes(1);
    store.getTabs = [];
    await flushPromises();
    expect(frame.isConnected).toBe(false);
  });

  it('preserves the existing iframe rendering when no custom container is supplied', async () => {
    store.getTabs[0]!.meta.iframeSrc = 'about:blank';
    wrapper = mount(IFrameRouterView, { attachTo: document.body });
    expect(wrapper.get('iframe').attributes('src')).toBe('about:blank');
    route.name = 'AnalysisTools';
    await flushPromises();
    expect(wrapper.get('iframe').isVisible()).toBe(false);
  });

  it('still disposes non-cached iframe routes when navigating away', async () => {
    store.getTabs[0]!.meta.keepAlive = false;
    store.getTabs[0]!.meta.iframeSrc = 'about:blank';
    wrapper = mount(IFrameRouterView);
    expect(wrapper.find('iframe').exists()).toBe(true);
    route.name = 'AnalysisTools';
    await flushPromises();
    expect(wrapper.find('iframe').exists()).toBe(false);
  });
});
