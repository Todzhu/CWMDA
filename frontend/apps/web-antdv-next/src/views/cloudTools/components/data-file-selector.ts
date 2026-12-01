export interface DataFileConfig {
  description?: string;
  extensions?: string | string[];
  key: string;
  label?: string;
  required?: boolean;
}

export interface DataFileExample {
  description?: string;
  key: string;
  name: string;
  url: string;
}

export interface DataFileInputSchema {
  files?: DataFileConfig[];
}

export const BINARY_EXTENSIONS = [
  'rds',
  'qs',
  'xls',
  'xlsx',
  'h5ad',
  'h5',
  'rdata',
  'rda',
  'loom',
  'zarr',
  'hdf5',
] as const;

const DEFAULT_FILE_CONFIG: DataFileConfig = {
  key: 'data',
  label: '数据表',
  required: true,
};

export function normalizeExtension(extension: string): string {
  const value = extension.trim().toLowerCase();
  if (!value) return '';
  return value.startsWith('.') ? value : `.${value}`;
}

export function getFileExtension(filename: string): string {
  const cleanName = filename.split(/[?#]/, 1)[0]?.split('/').pop() ?? '';
  const extension = cleanName.split('.').pop();
  return extension && extension !== cleanName ? extension.toLowerCase() : '';
}

export function isBinaryFile(filename: string): boolean {
  const extension = getFileExtension(filename);
  return BINARY_EXTENSIONS.includes(
    extension as (typeof BINARY_EXTENSIONS)[number],
  );
}

function normalizeExtensions(
  extensions: DataFileConfig['extensions'],
): string[] | undefined {
  if (!extensions) return undefined;
  const values = Array.isArray(extensions) ? extensions : extensions.split(',');
  const normalized = values
    .map((extension) => normalizeExtension(extension))
    .filter((extension) => extension.length > 1);
  return normalized.length > 0 ? normalized : undefined;
}

export function resolveFileConfigs(
  schema: DataFileInputSchema | null,
  examples?: DataFileExample[] | null,
): DataFileConfig[] {
  const schemaFiles = Array.isArray(schema?.files)
    ? schema.files.filter(
        (file) => typeof file?.key === 'string' && file.key.trim(),
      )
    : [];
  if (schemaFiles?.length) {
    return schemaFiles.map((file) => ({
      ...file,
      extensions: normalizeExtensions(file.extensions),
    }));
  }

  if (examples?.length) {
    return examples.map((example) => ({
      key: example.key,
      label: example.name || example.key,
      required: false,
    }));
  }

  return [{ ...DEFAULT_FILE_CONFIG }];
}

export function getFileAccept(
  config: DataFileConfig | undefined,
  fallbackExtensions: readonly string[] = [],
): string | undefined {
  const configuredExtensions = normalizeExtensions(config?.extensions);
  const extensions = configuredExtensions?.length
    ? configuredExtensions
    : fallbackExtensions
        .map((extension) => normalizeExtension(extension))
        .filter(Boolean);

  return extensions.length > 0 ? [...new Set(extensions)].join(',') : undefined;
}

export function isFileAccepted(
  filename: string,
  config: DataFileConfig | undefined,
  fallbackExtensions: readonly string[] = [],
): boolean {
  const accept = getFileAccept(config, fallbackExtensions);
  if (!accept) return true;

  const extension = getFileExtension(filename);
  return accept.split(',').includes(`.${extension}`);
}

export function getExampleFilename(example: DataFileExample): string {
  const filename = example.url.split(/[?#]/, 1)[0]?.split('/').pop() || '';
  return getFileExtension(filename) ? filename : example.name || filename;
}

/** Only offer a runnable example when every required slot has a compatible file. */
export function getCompleteExamples(
  configs: DataFileConfig[],
  examples?: DataFileExample[] | null,
): DataFileExample[] {
  const matched: DataFileExample[] = [];
  for (const config of configs) {
    const example = examples?.find(
      (item) =>
        item?.key === config.key &&
        item.url?.trim() &&
        isFileAccepted(getExampleFilename(item), config),
    );
    if (example) matched.push(example);
    else if (config.required) return [];
  }
  return matched;
}

export function isBinaryMode(
  configs: DataFileConfig[],
  examples?: DataFileExample[] | null,
): boolean {
  if (configs.length === 0) return false;

  return configs.every((config) => {
    const extensions = normalizeExtensions(config.extensions);
    if (extensions?.length) {
      return extensions.every((extension) =>
        BINARY_EXTENSIONS.includes(
          extension.slice(1) as (typeof BINARY_EXTENSIONS)[number],
        ),
      );
    }

    const example = examples?.find((item) => item.key === config.key);
    return Boolean(example?.url && isBinaryFile(getExampleFilename(example)));
  });
}

export function formatAcceptedExtensions(accept?: string): string {
  if (!accept) return '工具支持的文件';
  return accept
    .split(',')
    .map((extension) => extension.replace(/^\./, '').toUpperCase())
    .join(' / ');
}
