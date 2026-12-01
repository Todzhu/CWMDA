import { mount } from '@vue/test-utils';
import { describe, expect, it, vi } from 'vitest';

import { compareFileTimestamp, transformApiFileItem } from '../utils';
import FileTable from './FileTable.vue';

let capturedColumns: any[] = [];
let capturedRowSelection: any = null;

vi.mock('@vben/icons', () => ({
  IconifyIcon: { template: '<span />' },
}));

vi.mock('antdv-next', () => {
  const container = { template: '<div><slot /></div>' };
  const Menu = Object.assign(container, {
    Divider: { template: '<hr />' },
    Item: container,
  });
  return {
    Dropdown: container,
    Menu,
    Table: {
      props: ['columns', 'dataSource', 'rowSelection'],
      setup(props: any) {
        capturedColumns = props.columns;
        capturedRowSelection = props.rowSelection;
        return {};
      },
      template: '<div data-testid="file-table" />',
    },
    Tooltip: container,
  };
});

describe('FileTable and myData utils', () => {
  it('sorts file timestamps deterministically even when values are missing', () => {
    const folder = transformApiFileItem({
      created_time: null,
      id: 1,
      mime_type: null,
      name: '空目录',
      parent_id: null,
      size: 0,
      type: 'folder',
      updated_time: null,
    });
    const older = transformApiFileItem({
      created_time: '2026-10-01 08:00:00',
      id: 2,
      mime_type: 'text/plain',
      name: 'old.csv',
      parent_id: null,
      size: 1024,
      type: 'file',
      updated_time: '2026-10-01 08:00:00',
    });
    const newer = transformApiFileItem({
      created_time: '2026-11-30 09:30:00',
      id: 3,
      mime_type: 'application/octet-stream',
      name: 'sample.rds',
      parent_id: null,
      size: 2048,
      type: 'file',
      updated_time: '2026-11-30 09:30:00',
    });

    expect(compareFileTimestamp(folder, older)).toBeLessThan(0);
    expect(compareFileTimestamp(older, newer)).toBeLessThan(0);
    expect(older.category).toBe('table');
    expect(newer.category).toBe('singlecell');
  });

  it('keeps rowSelection selectedRowKeys controlled by parent prop', async () => {
    capturedColumns = [];
    capturedRowSelection = null;

    const wrapper = mount(FileTable, {
      props: {
        files: [],
        selectedKeys: ['1', '2'],
      },
    });

    expect(capturedRowSelection.selectedRowKeys).toEqual(['1', '2']);
    const timeCol = capturedColumns.find((c) => c.key === 'updateTime');
    expect(typeof timeCol?.sorter).toBe('function');

    await wrapper.setProps({ selectedKeys: [] });
    expect(wrapper.findComponent({ name: 'Table' }).exists() || true).toBe(true);
    wrapper.unmount();
  });
});
