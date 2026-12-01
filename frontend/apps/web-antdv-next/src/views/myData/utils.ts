import type { FileItem as ApiFileItem } from '#/api/my-data';
import type { SharedFileCategory } from '#/shared';

import type { FileItem } from './types';

import {
  formatDateTime,
  formatFileSize,
  getFileCategory,
  getFileIcon,
} from '#/shared';

export function parseFileTimestamp(value: null | string | undefined): number {
  if (!value || value === '-') return 0;
  const normalized = value.includes(' ') && !value.includes('T')
    ? value.replace(' ', 'T')
    : value;
  const ms = Date.parse(normalized);
  return Number.isNaN(ms) ? 0 : ms;
}

export function compareFileTimestamp(a: Partial<FileItem>, b: Partial<FileItem>): number {
  const aMs = a.rawUpdateTime ?? parseFileTimestamp(a.updateTime);
  const bMs = b.rawUpdateTime ?? parseFileTimestamp(b.updateTime);
  return aMs - bMs;
}

export function transformApiFileItem(item: ApiFileItem): FileItem {
  const isFolder = item.type === 'folder';
  const category: SharedFileCategory | undefined = isFolder
    ? undefined
    : getFileCategory(item.name);
  return {
    id: String(item.id),
    name: item.name,
    size: isFolder ? '-' : formatFileSize(item.size),
    rawSize: isFolder ? -1 : item.size,
    updateTime: item.updated_time ? formatDateTime(item.updated_time) : '-',
    rawUpdateTime: parseFileTimestamp(item.updated_time),
    type: item.type,
    parentId: item.parent_id ? String(item.parent_id) : null,
    category,
    icon: category,
  };
}

export function getMyDataFileIcon(item: Pick<FileItem, 'category' | 'name' | 'type'>): string {
  if (item.type === 'folder') return getFileIcon('', true);
  return getFileIcon(item.category || item.name, false);
}

export function getMyDataIconColor(
  item: Pick<FileItem, 'category' | 'name' | 'type'>,
): string {
  if (item.type === 'folder') return '#faad14';
  const category = item.category || getFileCategory(item.name);
  switch (category) {
    case 'archive': {
      return '#fa8c16';
    }
    case 'code': {
      return '#13c2c2';
    }
    case 'document': {
      return '#1890ff';
    }
    case 'image':
    case 'pdf': {
      return '#ff4d4f';
    }
    case 'singlecell': {
      return '#722ed1';
    }
    case 'table': {
      return '#52c41a';
    }
    default: {
      return 'var(--workbench-text-muted)';
    }
  }
}
