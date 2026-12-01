import type { KnockoutCheckRequest } from './knockout-preflight';

import { effectScope, ref } from 'vue';

import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import {
  useKnockoutPreflight,
  withKnockoutExampleGene,
} from './knockout-preflight';

const input = (gene: string): KnockoutCheckRequest => ({
  toolId: 2,
  data: {
    files: {},
    file_urls: { input: '/sample.rds' },
    file_contents: {},
    params: { ko_gene: gene },
  },
});
const result = (passed: boolean) => ({
  passed,
  code: passed ? 'ready' : 'insufficient_expression',
  message: 'checked',
  gene: 'LYZ',
  suggestions: [],
  warnings: [],
});
let scope: ReturnType<typeof effectScope>;
beforeEach(() => {
  vi.useFakeTimers();
  scope = effectScope();
});
afterEach(() => {
  scope.stop();
  vi.useRealTimers();
});

describe('knockout input checks', () => {
  it('fills a blank example target without replacing a research target or other parameters', () => {
    expect(withKnockoutExampleGene({ ko_gene: '', min_cells: 10 })).toEqual({
      ko_gene: 'LYZ',
      min_cells: 10,
    });
    const existing = { ko_gene: 'MMP17', min_cells: 10 };
    expect(withKnockoutExampleGene(existing)).toBe(existing);
  });

  it('debounces edits and blocks submission for insufficient expression', async () => {
    const request = ref<KnockoutCheckRequest | null>(input('M'));
    const api = vi.fn().mockResolvedValue(result(false));
    const check = scope.run(() => useKnockoutPreflight(request, api));
    if (!check) throw new Error('The test scope must be active');
    request.value = input('MMP17');
    await vi.advanceTimersByTimeAsync(700);
    expect(api).toHaveBeenCalledTimes(1);
    expect(api.mock.calls[0]?.[1].params.ko_gene).toBe('MMP17');
    expect(check.status.value).toBe('blocked');
    expect(await check.ensureValid()).toBe(false);
  });

  it('ignores a successful stale response when the file or gene changes', async () => {
    const request = ref<KnockoutCheckRequest | null>(input('LYZ'));
    let finishOld!: (value: ReturnType<typeof result>) => void;
    const api = vi
      .fn()
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            finishOld = resolve;
          }),
      )
      .mockResolvedValueOnce(result(false));
    const check = scope.run(() => useKnockoutPreflight(request, api));
    if (!check) throw new Error('The test scope must be active');
    const old = check.ensureValid();
    request.value = input('MMP17');
    finishOld(result(true));
    expect(await old).toBe(false);
    expect(check.status.value).toBe('waiting');
    await vi.advanceTimersByTimeAsync(700);
    expect(check.status.value).toBe('blocked');
  });

  it('invalidates a previous pass immediately when the input is cleared', async () => {
    const request = ref<KnockoutCheckRequest | null>(input('LYZ'));
    const api = vi.fn().mockResolvedValue(result(true));
    const check = scope.run(() => useKnockoutPreflight(request, api));
    if (!check) throw new Error('The test scope must be active');
    expect(await check.ensureValid()).toBe(true);
    request.value = null;
    expect(check.status.value).toBe('idle');
    expect(check.result.value).toBeNull();
    expect(await check.ensureValid()).toBe(false);
  });

  it('keeps submission blocked on network failure and allows a retry', async () => {
    const request = ref<KnockoutCheckRequest | null>(input('LYZ'));
    const api = vi
      .fn()
      .mockRejectedValueOnce(new Error('offline'))
      .mockResolvedValueOnce(result(true));
    const check = scope.run(() => useKnockoutPreflight(request, api));
    if (!check) throw new Error('The test scope must be active');
    expect(await check.ensureValid()).toBe(false);
    expect(check.status.value).toBe('error');
    expect(await check.retry()).toBe(true);
  });
});
