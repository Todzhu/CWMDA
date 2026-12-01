import { describe, expect, it } from 'vitest';

import { defaultReportTitle, formatBytes, validSampleIds } from './helpers';

describe('single-cell QC helpers', () => {
  it('builds a title and selects only valid samples', () => {
    expect(defaultReportTitle('小鼠项目')).toBe('小鼠项目单细胞测序质控报告');
    expect(
      validSampleIds([
        { sample_id: 'A', valid: true },
        { sample_id: 'B', valid: false },
      ] as any),
    ).toEqual(['A']);
    expect(formatBytes(1024 ** 4)).toBe('1.00 TB');
  });
});
