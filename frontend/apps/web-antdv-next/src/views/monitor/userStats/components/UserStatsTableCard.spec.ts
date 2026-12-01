import { mount } from '@vue/test-utils';
import { describe, expect, it, vi } from 'vitest';

import UserStatsTableCard from './UserStatsTableCard.vue';

let capturedColumns: any[] = [];

vi.mock('antdv-next', () => ({
  Card: { template: '<div><slot name="extra" /><slot /></div>' },
  InputSearch: { template: '<input />' },
  Table: {
    props: ['columns', 'dataSource'],
    setup(props: any) {
      capturedColumns = props.columns;
      return {};
    },
    template: '<div data-testid="user-stats-table" />',
  },
  Tag: { template: '<span><slot /></span>' },
}));

describe('UserStatsTableCard', () => {
  it('omits misleading client-side sorters on server-paginated columns', () => {
    capturedColumns = [];
    mount(UserStatsTableCard, {
      props: {
        days: 30,
        keyword: '',
        loading: false,
        page: 1,
        pageSize: 20,
        total: 0,
        users: [],
      },
    });

    expect(capturedColumns.length).toBeGreaterThan(0);
    for (const column of capturedColumns) {
      expect(column.sorter).toBeUndefined();
    }
  });
});
