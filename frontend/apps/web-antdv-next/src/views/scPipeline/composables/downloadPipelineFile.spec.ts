import { beforeEach, describe, expect, it, vi } from 'vitest';

import { downloadPipelineFile } from './downloadPipelineFile';

const createTicket = vi.hoisted(() => vi.fn());
vi.mock('#/api/sc-pipeline', () => ({
  createPipelineFileDownloadTicketApi: createTicket,
}));

beforeEach(() => {
  vi.clearAllMocks();
});

describe('single-cell file download', () => {
  it('starts a named browser download without creating a large blob', async () => {
    const directUrl = '/api/v1/sc-pipeline/137/downloads/temporary-ticket';
    createTicket.mockResolvedValue({ download_url: directUrl });
    const click = vi
      .spyOn(HTMLAnchorElement.prototype, 'click')
      .mockImplementation(function (this: HTMLAnchorElement) {
        expect(this.pathname).toBe(directUrl);
        expect(this.download).toBe('result.h5ad');
        expect(this.isConnected).toBe(true);
      });
    try {
      const url =
        '/api/v1/sc-pipeline/137/files/06-Cell_type_annotation/result.h5ad';
      await downloadPipelineFile(url, 'result.h5ad');
      expect(createTicket).toHaveBeenCalledWith(url);
      expect(click).toHaveBeenCalledOnce();
      expect(document.querySelector('a[download="result.h5ad"]')).toBeNull();
    } finally {
      click.mockRestore();
    }
  });
});
