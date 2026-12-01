import { beforeEach, describe, expect, it, vi } from 'vitest';

const get = vi.hoisted(() => vi.fn());
vi.mock('#/api/request', () => ({ requestClient: { get } }));

import { getPipelineResultImageApi } from './sc-pipeline';

beforeEach(() => { vi.resetAllMocks(); });

describe('protected pipeline images', () => {
  it('uses the authenticated client for the binary image response', async () => {
    const blob = new Blob(['png'], { type: 'image/png' });
    get.mockResolvedValue(blob);
    const signal = new AbortController().signal;
    const url = '/api/v1/sc-pipeline/42/files/data_load/qc_violin.png?v=latest';
    await expect(getPipelineResultImageApi(url, signal)).resolves.toBe(blob);
    expect(get).toHaveBeenCalledWith(url, {
      responseType: 'blob', responseReturn: 'body', signal,
    });
  });

  it.each(['https://example.com/image.png', '//example.com/image.png'])('never sends credentials to an external image: %s', async (url) => {
    await expect(getPipelineResultImageApi(url)).rejects.toThrow();
    expect(get).not.toHaveBeenCalled();
  });

  it('rejects an HTML or JSON response instead of displaying it as an image', async () => {
    get.mockResolvedValue(new Blob(['login required'], { type: 'application/json' }));
    await expect(getPipelineResultImageApi('/api/v1/sc-pipeline/42/files/qc.png')).rejects.toThrow();
  });
});
