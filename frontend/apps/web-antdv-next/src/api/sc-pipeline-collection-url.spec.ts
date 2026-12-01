import { beforeEach, describe, expect, it, vi } from 'vitest';

import { createPipelineApi, listPipelinesApi } from './sc-pipeline';

const get = vi.hoisted(() => vi.fn());
const post = vi.hoisted(() => vi.fn());
vi.mock('#/api/request', () => ({ requestClient: { get, post } }));

beforeEach(() => vi.resetAllMocks());

describe('single-cell collection requests', () => {
  it('uses a fresh URL so browsers do not reuse the stale 301 redirect', async () => {
    const url = '/api/v1/sc-pipeline?v=20261016';
    get.mockResolvedValue({ items: [], total: 0, page: 1, page_size: 100 });
    await listPipelinesApi();
    expect(get).toHaveBeenCalledWith(url, { params: { page_size: 100, keyword: undefined } });

    const data = { name: 'project' };
    await createPipelineApi(data);
    expect(post).toHaveBeenCalledWith(url, data, { timeout: 5 * 60 * 1000 });
  });
});
