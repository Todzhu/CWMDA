import { mount } from '@vue/test-utils';
import { describe, expect, it, vi } from 'vitest';

vi.mock('antdv-next', () => ({
  Tag: {
    props: ['color'],
    template: '<span class="mock-tag" :data-color="color"><slot /></span>',
  },
}));

import StatusTag from '../components/StatusTag.vue';
import {
  formatDateTime,
  formatFileSize,
  getFileCategory,
  getFileExtension,
  getFileIcon,
} from './format';

describe('shared format utilities', () => {
  it('formats byte sizes across units cleanly', () => {
    expect(formatFileSize(null)).toBe('-');
    expect(formatFileSize(0)).toBe('0 B');
    expect(formatFileSize(512)).toBe('512 B');
    expect(formatFileSize(1536)).toBe('1.5 KB');
    expect(formatFileSize(10 * 1024 * 1024)).toBe('10.0 MB');
    expect(formatFileSize(2.5 * 1024 * 1024 * 1024)).toBe('2.5 GB');
  });

  it('detects file extensions, categories, and icons consistently', () => {
    expect(getFileExtension('data/sample.tar.gz?v=1')).toBe('gz');
    expect(getFileExtension('README')).toBe('');
    expect(getFileCategory('result.h5ad')).toBe('singlecell');
    expect(getFileCategory('matrix.rds')).toBe('singlecell');
    expect(getFileCategory('plot.png')).toBe('image');
    expect(getFileCategory('counts.tsv')).toBe('table');
    expect(getFileIcon('folder-name', true)).toBe('lucide:folder');
    expect(getFileIcon('result.h5ad')).toBe('lucide:database');
  });

  it('parses timestamps safely including assumeUtc for naive backend strings', () => {
    expect(formatDateTime(null)).toBe('-');
    const localFormatted = formatDateTime('2026-11-27T08:00:00');
    expect(localFormatted).toMatch(/^2026-11-27 08:00:00$/);

    const utcParsed = formatDateTime('2026-11-27T00:00:00', { assumeUtc: true });
    expect(utcParsed).toMatch(/^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/);
  });
});

describe('StatusTag', () => {
  it('renders known statuses and gracefully falls back on unknown statuses without throwing', () => {
    const running = mount(StatusTag, { props: { status: 'running' } });
    expect(running.text()).toBe('运行中');
    expect(running.get('.mock-tag').attributes('data-color')).toBe('processing');
    running.unmount();

    const unknown = mount(StatusTag, { props: { status: 'custom_mystery_state' } });
    expect(unknown.text()).toBe('custom_mystery_state');
    expect(unknown.get('.mock-tag').attributes('data-color')).toBe('default');
    unknown.unmount();
  });
});
