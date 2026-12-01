import { beforeEach, describe, expect, it, vi } from 'vitest';

const post = vi.hoisted(() => vi.fn());
vi.mock('#/api/request', () => ({ requestClient: { post } }));

import { executeAnalysisTool } from './analysis-tools';

beforeEach(() => {
  vi.resetAllMocks();
});

describe('analysis table submission', () => {
  it('uploads the current edited table as multipart and keeps large content out of execute JSON', async () => {
    const content = 'celltype\tgroup\n' + 'T\tedited\n'.repeat(2_100_000);
    expect(new Blob([content]).size).toBeGreaterThan(16 * 1024 * 1024);
    const data = Object.freeze({
      files: Object.freeze({ data_input: 42 }),
      file_contents: Object.freeze({ data_input: content }),
      file_urls: Object.freeze({
        data_input: '/original.csv',
        reference: '/reference.rds',
      }),
      params: Object.freeze({ celltype: 'celltype', group: 'group' }),
    });
    const response = { task_id: 9, status: 'pending', is_long_running: false };
    post.mockResolvedValueOnce({ temp_path: '/median/1/temp/edited.csv' });
    post.mockResolvedValueOnce(response);

    await expect(executeAnalysisTool(3, data)).resolves.toEqual(response);

    const [uploadUrl, form, config] = post.mock.calls[0]!;
    expect(uploadUrl).toBe('/api/v1/sys/analysis-tools/upload-temp');
    expect(form).toBeInstanceOf(FormData);
    const file = form.get('file') as File;
    expect(file.name).toBe('data_input.csv');
    expect(await file.text()).toBe(content);
    expect(config.headers['Content-Type']).toBe('multipart/form-data');
    const [executeUrl, body] = post.mock.calls[1]!;
    expect(executeUrl).toBe('/api/v1/sys/analysis-tools/3/execute');
    expect(body).toEqual({
      ...data,
      file_contents: {},
      file_urls: {
        data_input: '/median/1/temp/edited.csv',
        reference: '/reference.rds',
      },
    });
    expect(JSON.stringify(body).length).toBeLessThan(1000);
    expect(data.file_contents.data_input).toBe(content);
    expect(data.file_urls.data_input).toBe('/original.csv');
  });

  it.each(['rejected', 'missing path'])(
    'does not submit a task when upload is %s',
    async (failure) => {
      if (failure === 'rejected')
        post.mockRejectedValueOnce(new Error('上传配额不足'));
      else post.mockResolvedValueOnce({ original_name: 'data_input.csv' });

      await expect(
        executeAnalysisTool(3, {
          files: {},
          file_contents: { data_input: 'celltype\tgroup\nT\tA' },
          params: {},
        }),
      ).rejects.toThrow(
        failure === 'rejected' ? '上传配额不足' : '临时文件路径',
      );
      expect(post).toHaveBeenCalledTimes(1);
      expect(post.mock.calls[0]![0]).toBe(
        '/api/v1/sys/analysis-tools/upload-temp',
      );
    },
  );

  it('keeps existing file references without uploading empty content', async () => {
    post.mockResolvedValue({ task_id: 10 });
    await executeAnalysisTool(3, {
      files: { data_input: 42 },
      file_contents: { data_input: '' },
      file_urls: { reference: '/reference.rds' },
      params: {},
    });
    expect(post).toHaveBeenCalledTimes(1);
    expect(post).toHaveBeenCalledWith('/api/v1/sys/analysis-tools/3/execute', {
      files: { data_input: 42 },
      file_contents: {},
      file_urls: { reference: '/reference.rds' },
      params: {},
    });
  });
});
