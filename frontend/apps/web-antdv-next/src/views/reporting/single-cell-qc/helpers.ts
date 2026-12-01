import type { SingleCellQcSample } from '#/api/reporting';

export function defaultReportTitle(projectName: string) {
  return projectName.trim()
    ? `${projectName.trim()}单细胞测序质控报告`
    : '单细胞测序质控报告';
}

export function validSampleIds(samples: SingleCellQcSample[]) {
  return samples.filter((sample) => sample.valid).map((sample) => sample.sample_id);
}

export function formatBytes(bytes: number) {
  if (!Number.isFinite(bytes) || bytes <= 0) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  const index = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  return `${(bytes / 1024 ** index).toFixed(index > 2 ? 2 : 1)} ${units[index]}`;
}
