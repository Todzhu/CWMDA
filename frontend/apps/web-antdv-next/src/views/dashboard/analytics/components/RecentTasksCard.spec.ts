import { mount } from '@vue/test-utils';
import { describe, expect, it, vi } from 'vitest';

import RecentTasksCard from './RecentTasksCard.vue';

vi.mock('@vben/icons', () => ({
  IconifyIcon: { props: ['icon'], template: '<span :data-icon="icon" />' },
}));

vi.mock('antdv-next', () => ({
  Button: { template: '<button type="button"><slot /></button>' },
  Empty: { props: ['description'], template: '<div>{{ description }}</div>' },
  Progress: {
    props: ['percent', 'status'],
    template: '<div :data-percent="percent" :data-status="status" />',
  },
  Skeleton: { template: '<div data-testid="skeleton" />' },
  Tag: {
    props: ['color'],
    template:
      '<span :data-color="color"><slot name="icon" /><slot /></span>',
  },
}));

describe('RecentTasksCard', () => {
  it('renders unknown task status safely with fallback metadata', () => {
    const wrapper = mount(RecentTasksCard, {
      props: {
        loading: false,
        tasks: [
          {
            created_at: '2026-11-30T01:00:00Z',
            id: 101,
            progress: 45,
            status: 'queued_custom_state' as any,
            task_name: '异常状态测试任务',
            tool_name: 'PCA',
          } as any,
        ],
      },
    });

    expect(wrapper.text()).toContain('异常状态测试任务');
    expect(wrapper.text()).toContain('queued_custom_state');
    expect(wrapper.text()).toContain('查看详情');
  });

  it('emits selectTask and viewAll interactions', async () => {
    const task = {
      created_at: '2026-11-30T01:00:00Z',
      id: 7,
      progress: 100,
      status: 'completed',
      task_name: '完成任务',
      tool_name: 'Volcano',
    } as any;

    const wrapper = mount(RecentTasksCard, {
      props: { loading: false, tasks: [task] },
    });

    await wrapper.get('.task-row').trigger('click');
    expect(wrapper.emitted('selectTask')?.[0]).toEqual([task]);

    await wrapper.get('.panel-header button').trigger('click');
    expect(wrapper.emitted('viewAll')).toHaveLength(1);
  });
});
