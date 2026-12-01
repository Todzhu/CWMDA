import { beforeEach, describe, expect, it, vi } from 'vitest';

import { useReportDownload } from './useReportDownload';

const prepare = vi.hoisted(() => vi.fn());
vi.mock('#/api/sc-pipeline', () => ({ preparePipelineResultsDownloadApi: prepare }));
vi.mock('antdv-next', () => ({
  message: {
    error: vi.fn(),
    loading: vi.fn(),
    success: vi.fn(),
    warning: vi.fn(),
  },
}));

beforeEach(() => vi.clearAllMocks());

describe('single-cell report download', () => {
  it('starts a direct ZIP download after server preparation', async () => {
    prepare.mockResolvedValue({
      download_url: '/api/v1/sc-pipeline/130/downloads/temporary-ticket',
    });
    const click = vi
      .spyOn(HTMLAnchorElement.prototype, 'click')
      .mockImplementation(function (this: HTMLAnchorElement) {
        expect(this.pathname).toBe(
          '/api/v1/sc-pipeline/130/downloads/temporary-ticket',
        );
        expect(this.isConnected).toBe(true);
      });
    try {
      const { downloadReportResults, reportDownloadLoading } =
        useReportDownload();
      await downloadReportResults(130);
      expect(prepare).toHaveBeenCalledWith(130);
      expect(click).toHaveBeenCalledOnce();
      expect(reportDownloadLoading.value).toBe(false);
    } finally {
      click.mockRestore();
    }
  });
});
