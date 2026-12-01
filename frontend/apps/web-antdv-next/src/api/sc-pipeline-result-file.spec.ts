import { beforeEach, describe, expect, it, vi } from 'vitest';

import {
  createPipelineFileDownloadTicketApi,
  getPipelineResultFileApi,
} from './sc-pipeline';

const get = vi.hoisted(() => vi.fn());
const post = vi.hoisted(() => vi.fn());
vi.mock('#/api/request', () => ({ requestClient: { get, post } }));

beforeEach(() => vi.resetAllMocks());

describe('protected single-cell result files', () => {
  it('preserves the selected result version in the download ticket', async () => {
    await createPipelineFileDownloadTicketApi('/api/v1/sc-pipeline/130/files/report.html?version=run-42');
    expect(post).toHaveBeenCalledWith('/api/v1/sc-pipeline/130/file-download-ticket', {
      file_path: 'report.html', version: 'run-42',
    });
  });
  it('requests a scoped download ticket for a large result file', async () => {
    const url =
      '/api/v1/sc-pipeline/130/files/06-Cell_type_annotation/result.h5ad';
    post.mockResolvedValue({
      download_url: '/api/v1/sc-pipeline/130/downloads/ticket',
    });
    await createPipelineFileDownloadTicketApi(url);
    expect(post).toHaveBeenCalledWith(
      '/api/v1/sc-pipeline/130/file-download-ticket',
      {
        file_path: '06-Cell_type_annotation/result.h5ad',
      },
    );
  });

  it('uses the authenticated client to fetch report.rmd as a blob', async () => {
    const blob = new Blob(['report source'], {
      type: 'application/octet-stream',
    });
    get.mockResolvedValue(blob);
    const url = '/api/v1/sc-pipeline/137/files/report.rmd';
    await expect(getPipelineResultFileApi(url)).resolves.toBe(blob);
    expect(get).toHaveBeenCalledWith(url, {
      responseType: 'blob',
      responseReturn: 'body',
      signal: undefined,
    });
  });

  it.each([
    'https://example.com/report.rmd',
    '//example.com/report.rmd',
    '/api/v1/sc-pipeline/137/files/report.rmd#fragment',
  ])('rejects an untrusted file address: %s', async (url) => {
    await expect(getPipelineResultFileApi(url)).rejects.toThrow(
      '无效的结果文件地址',
    );
    expect(get).not.toHaveBeenCalled();
  });
});
