import type { PipelineState, PipelineStatusPayload } from '../types/pipeline';

import { describe, expect, it, vi } from 'vitest';

import { mergePipelineStatus } from './mergePipelineStatus';

const state = (): PipelineState => ({
  id: '7', name: 'Example', currentStep: 4, status: 'running',
  createdAt: new Date(), updatedAt: new Date(),
  steps: [{
    stepType: 'cell_annotation', status: 'running', taskId: 'task-1', resultVersion: 'result-1',
    params: { tissue: 'lung' }, result: { images: { UMAP: 'image' }, logs: ['old'] },
  }],
});

const payload = (step: Partial<PipelineStatusPayload['steps'][number]> = {}): PipelineStatusPayload => ({
  id: 7, partial: true, status: 'running', current_step: 4, updated_at: '2026-11-02T00:00:00Z',
  steps: [{
    step_index: 0, step_type: 'cell_annotation', status: 'running',
    task_id: 'task-1', result_version: 'result-1', ...step,
  }],
});

describe('partial pipeline updates', () => {
  it('appends logs while retaining result images and locally edited parameters', async () => {
    const current = state();
    const load = vi.fn();
    await mergePipelineStatus(current, payload({ logs: ['next'] }), load);
    expect(current.steps[0]?.result).toEqual({ images: { UMAP: 'image' }, logs: ['old', 'next'] });
    expect(current.steps[0]?.params).toEqual({ tissue: 'lung' });
    expect(load).not.toHaveBeenCalled();
  });

  it('replaces the log prefix when a stream reconnects', async () => {
    const current = state();
    await mergePipelineStatus(current, payload({ logs: ['fresh'], log_reset: true }), vi.fn());
    expect(current.steps[0]?.result?.logs).toEqual(['fresh']);
  });

  it('clears the previous task logs on a status-only poll for a new task', async () => {
    const current = state();
    await mergePipelineStatus(current, payload({ task_id: 'task-2', status: 'queued' }), vi.fn());
    expect(current.steps[0]?.result?.logs).toEqual([]);
    expect(current.steps[0]?.result?.images).toEqual({ UMAP: 'image' });
  });

  it('reloads auxiliary completion even when the main result version is unchanged', async () => {
    const current = state();
    const result = { logs: ['Dotplot failed'], images: { UMAP: 'image' } };
    const load = vi.fn().mockResolvedValue({
      status: 'completed', task_id: 'task-1', result_version: 'result-1',
      result_data: result, error_message: 'Dotplot failed',
    });
    await mergePipelineStatus(current, payload({ status: 'completed' }), load);
    expect(load).toHaveBeenCalledWith(0);
    expect(current.steps[0]?.result).toEqual(result);
    expect(current.steps[0]?.errorMessage).toBe('Dotplot failed');
  });

  it('does not fetch full results while a job remains queued', async () => {
    const current = state();
    current.steps[0]!.status = 'queued';
    const load = vi.fn();
    await mergePipelineStatus(current, payload({ status: 'queued' }), load);
    expect(load).not.toHaveBeenCalled();
  });

  it('keeps an unfinished local status when fetching the completed result fails', async () => {
    const current = state();
    await expect(mergePipelineStatus(current, payload({ status: 'completed' }), vi.fn().mockRejectedValue(new Error('offline')))).rejects.toThrow('offline');
    expect(current.steps[0]?.status).toBe('running');
  });

  it('preserves accumulated live logs when step refresh after SSE fallback has empty logs', async () => {
    const current = state();
    current.steps[0]!.result = { images: { UMAP: 'image' }, logs: ['line-1', 'line-2'] };
    const load = vi.fn().mockResolvedValue({
      status: 'running',
      task_id: 'task-1',
      result_version: 'result-2',
      result_data: { images: { UMAP: 'image-v2' } },
      params: {},
    });
    await mergePipelineStatus(current, payload({ result_version: 'result-2' }), load);
    expect(current.steps[0]?.result?.logs).toEqual(['line-1', 'line-2']);
    expect(current.steps[0]?.result?.images).toEqual({ UMAP: 'image-v2' });
  });
});
