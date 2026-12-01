import { requestClient } from '#/api/request';

// ========== 类型定义 ==========

export interface FileItem {
  id: number;
  name: string;
  type: 'file' | 'folder';
  size: number;
  parent_id: null | number;
  mime_type: null | string;
  created_time: null | string;
  updated_time: null | string;
}

export interface FileListResponse {
  items: FileItem[];
  total: number;
}

// ========== API 路径 ==========
const BASE_URL = '/api/v1/sys/my-data';

// ========== 文件列表 API ==========

/**
 * 获取文件列表
 */
export async function getMyDataFiles(params?: {
  keyword?: string;
  parent_id?: number;
}) {
  // 过滤掉 undefined 值，防止发送无效参数
  const cleanParams = params
    ? Object.fromEntries(
        Object.entries(params).filter(
          ([_, v]) => v !== undefined && v !== null,
        ),
      )
    : undefined;
  return requestClient.get<FileListResponse>(`${BASE_URL}/files`, {
    params: cleanParams,
  });
}

// ========== 文件夹操作 ==========

/**
 * 新建文件夹
 */
export async function createMyDataFolder(data: {
  name: string;
  parent_id?: null | number;
}) {
  return requestClient.post<FileItem>(`${BASE_URL}/folders`, data);
}

// ========== 文件上传 ==========

export interface UploadMyDataFileOptions {
  onUploadProgress?: (percent: number) => void;
}

/**
 * 上传文件（支持大文件，超时5分钟）
 */
export async function uploadMyDataFile(
  file: File,
  parentId?: null | number,
  options?: UploadMyDataFileOptions,
) {
  const formData = new FormData();
  formData.append('file', file);
  const params = parentId ? { parent_id: parentId } : undefined;
  return requestClient.post<FileItem>(`${BASE_URL}/upload`, formData, {
    params,
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 300_000, // 5分钟超时
    onUploadProgress: options?.onUploadProgress
      ? (progressEvent) => {
          const total = progressEvent.total || file.size || 0;
          if (total > 0) {
            const percent = Math.min(
              100,
              Math.max(0, Math.round((progressEvent.loaded * 100) / total)),
            );
            options.onUploadProgress?.(percent);
          }
        }
      : undefined,
  });
}

// ========== 下载文件 ==========

/**
 * 下载文件
 */
export async function downloadMyDataFile(fileId: number) {
  return requestClient.get(`${BASE_URL}/download/${fileId}`, {
    responseType: 'blob',
    responseReturn: 'body',
  });
}

// ========== 文件操作 ==========

/**
 * 重命名文件/文件夹
 */
export async function renameMyDataFile(fileId: number, name: string) {
  return requestClient.put<FileItem>(`${BASE_URL}/${fileId}/rename`, { name });
}

/**
 * 移动文件/文件夹
 */
export async function moveMyDataFile(
  fileId: number,
  targetParentId: null | number,
) {
  return requestClient.put<FileItem>(`${BASE_URL}/${fileId}/move`, {
    target_parent_id: targetParentId,
  });
}

/**
 * 删除文件/文件夹
 */
export async function deleteMyDataFile(fileId: number) {
  return requestClient.delete(`${BASE_URL}/${fileId}`);
}

/**
 * 批量删除
 */
export async function batchDeleteMyDataFiles(ids: number[]) {
  return requestClient.delete(`${BASE_URL}/batch`, { data: { ids } });
}

// ========== 存储用量 ==========

export interface StorageUsage {
  used: number;
  quota: number;
  percent: number;
}

/**
 * 获取存储用量
 */
export async function getStorageUsage() {
  return requestClient.get<StorageUsage>(`${BASE_URL}/storage`);
}

/**
 * 获取当前用户所有文件夹（用于移动目标目录树）
 */
export async function getMyDataFolders() {
  return requestClient.get<FileItem[]>(`${BASE_URL}/folders`);
}

export interface MyDataTextPreview {
  filename: string;
  mime_type: null | string;
  total_size: number;
  truncated: boolean;
  content: string;
}

/**
 * 安全预览文本或表格文件前段内容
 */
export async function previewMyDataText(fileId: number, maxBytes?: number) {
  return requestClient.get<MyDataTextPreview>(`${BASE_URL}/${fileId}/preview`, {
    params: maxBytes ? { max_bytes: maxBytes } : undefined,
  });
}
