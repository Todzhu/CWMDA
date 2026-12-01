/**
 * 跨业务域共享的格式化与文件辅助工具
 */

export type SharedFileCategory =
  | 'archive'
  | 'code'
  | 'document'
  | 'image'
  | 'other'
  | 'pdf'
  | 'singlecell'
  | 'table';

const SIZE_UNITS = ['B', 'KB', 'MB', 'GB', 'TB'] as const;

export function formatFileSize(bytes: null | number | undefined): string {
  if (bytes === null || bytes === undefined || !Number.isFinite(bytes) || bytes < 0) {
    return '-';
  }
  if (bytes === 0) return '0 B';
  let value = bytes;
  let unitIndex = 0;
  while (value >= 1024 && unitIndex < SIZE_UNITS.length - 1) {
    value /= 1024;
    unitIndex++;
  }
  const decimals = unitIndex === 0 ? 0 : value >= 100 ? 0 : 1;
  return `${value.toFixed(decimals)} ${SIZE_UNITS[unitIndex]}`;
}

export function getFileExtension(filename: string): string {
  const clean = filename.split(/[?#]/)[0] || '';
  const base = clean.split('/').pop() || '';
  const dot = base.lastIndexOf('.');
  if (dot <= 0) return '';
  return base.slice(dot + 1).toLowerCase();
}

export function getFileCategory(filename: string): SharedFileCategory {
  const ext = getFileExtension(filename);
  if (['bmp', 'gif', 'jpeg', 'jpg', 'png', 'svg', 'webp'].includes(ext)) {
    return 'image';
  }
  if (ext === 'pdf') return 'pdf';
  if (['csv', 'tsv', 'txt', 'xls', 'xlsx'].includes(ext)) return 'table';
  if (['h5ad', 'loom', 'rda', 'rdata', 'rds'].includes(ext)) return 'singlecell';
  if (['bz2', 'gz', 'rar', 'tar', 'tgz', 'xz', 'zip'].includes(ext)) {
    return 'archive';
  }
  if (
    ['css', 'html', 'js', 'json', 'py', 'r', 'rmd', 'sh', 'sql', 'ts', 'xml', 'yaml', 'yml'].includes(ext)
  ) {
    return 'code';
  }
  if (['doc', 'docx', 'log', 'md', 'ppt', 'pptx'].includes(ext)) {
    return 'document';
  }
  return 'other';
}

export function getFileIcon(
  filenameOrCategory: string,
  isFolder = false,
): string {
  if (isFolder) return 'lucide:folder';
  const category = (
    ['archive', 'code', 'document', 'image', 'other', 'pdf', 'singlecell', 'table'].includes(
      filenameOrCategory,
    )
      ? filenameOrCategory
      : getFileCategory(filenameOrCategory)
  ) as SharedFileCategory;

  switch (category) {
    case 'archive': {
      return 'lucide:file-archive';
    }
    case 'code': {
      return 'lucide:file-code';
    }
    case 'document':
    case 'pdf': {
      return 'lucide:file-text';
    }
    case 'image': {
      return 'lucide:file-image';
    }
    case 'singlecell': {
      return 'lucide:database';
    }
    case 'table': {
      return 'lucide:file-spreadsheet';
    }
    default: {
      return 'lucide:file';
    }
  }
}

function parseTimestamp(
  value: Date | null | string | undefined,
  assumeUtc = false,
): Date | null {
  if (!value) return null;
  if (value instanceof Date) {
    return Number.isNaN(value.getTime()) ? null : value;
  }
  const raw = String(value).trim();
  if (!raw) return null;
  const hasTimezone = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(raw);
  const normalized =
    assumeUtc && !hasTimezone
      ? `${raw.replace(' ', 'T')}Z`
      : raw.includes(' ') && !raw.includes('T')
        ? raw.replace(' ', 'T')
        : raw;
  const date = new Date(normalized);
  return Number.isNaN(date.getTime()) ? null : date;
}

export function formatDateTime(
  value: Date | null | string | undefined,
  options?: { assumeUtc?: boolean; fallback?: string },
): string {
  const date = parseTimestamp(value, options?.assumeUtc ?? false);
  if (!date) return options?.fallback ?? '-';
  const pad = (n: number) => String(n).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
}

export function formatRelativeTime(
  value: Date | null | string | undefined,
  options?: { assumeUtc?: boolean },
): string {
  const date = parseTimestamp(value, options?.assumeUtc ?? false);
  if (!date) return '-';
  const diffMs = Date.now() - date.getTime();
  const minutes = Math.floor(diffMs / 60_000);
  if (minutes < 1) return '刚刚';
  if (minutes < 60) return `${minutes}分钟前`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}小时前`;
  const days = Math.floor(hours / 24);
  if (days < 7) return `${days}天前`;
  return formatDateTime(date);
}

export function triggerBlobDownload(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.append(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
