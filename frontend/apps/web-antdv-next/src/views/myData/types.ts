import type { SharedFileCategory } from '#/shared';

export interface FileItem {
  category?: SharedFileCategory;
  icon?: string;
  id: string;
  name: string;
  parentId: null | string;
  rawSize?: number;
  rawUpdateTime?: number;
  size: string;
  type: 'file' | 'folder';
  updateTime: string;
}

export interface MyDataUploadProgress {
  current: number;
  fileName: string;
  filePercent: number;
  total: number;
}
