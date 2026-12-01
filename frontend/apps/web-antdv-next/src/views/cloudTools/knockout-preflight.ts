import type { Ref } from 'vue';

import type {
  ExecuteToolRequest,
  KnockoutPreflightResult,
} from '#/api/analysis-tools';

import { computed, onScopeDispose, ref, watch } from 'vue';

export interface KnockoutCheckRequest {
  toolId: number;
  data: ExecuteToolRequest;
}

export function isKnockoutTool(scriptPath?: null | string) {
  return (
    scriptPath?.endsWith('scRNA/scTenifoldKnk/scripts/scTenifoldKnk.R') ?? false
  );
}

/** Loading a demo only fills a blank target. Existing research parameters are retained. */
export function withKnockoutExampleGene(values: Record<string, unknown>) {
  if (typeof values.ko_gene === 'string' && values.ko_gene.trim())
    return values;
  return { ...values, ko_gene: 'LYZ' };
}

export function useKnockoutPreflight(
  request: Readonly<Ref<KnockoutCheckRequest | null>>,
  check: (
    toolId: number,
    data: ExecuteToolRequest,
    signal?: AbortSignal,
  ) => Promise<KnockoutPreflightResult>,
) {
  const result = ref<KnockoutPreflightResult | null>(null);
  const status = ref<
    'blocked' | 'checking' | 'error' | 'idle' | 'passed' | 'waiting'
  >('idle');
  const error = ref('');
  const key = computed(() =>
    request.value ? JSON.stringify(request.value) : '',
  );
  let generation = 0;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let controller: AbortController | undefined;
  let pending: Promise<boolean> | undefined;

  async function run(): Promise<boolean> {
    clearTimeout(timer);
    if (!request.value) return false;
    if (pending) return pending;
    const currentKey = key.value;
    const currentGeneration = generation;
    const snapshot = JSON.parse(currentKey) as KnockoutCheckRequest;
    const currentController = new AbortController();
    controller = currentController;
    status.value = 'checking';
    error.value = '';
    const work = (async () => {
      try {
        const checked = await check(
          snapshot.toolId,
          snapshot.data,
          currentController.signal,
        );
        if (currentGeneration !== generation || currentKey !== key.value)
          return false;
        result.value = checked;
        status.value = checked.passed ? 'passed' : 'blocked';
        return checked.passed;
      } catch (error_: any) {
        if (currentGeneration !== generation) return false;
        result.value = null;
        status.value = 'error';
        error.value =
          [error_?.msg, error_?.message].find(
            (value) => typeof value === 'string' && value.trim(),
          ) || '表达预检查暂不可用，请重试；任务尚未提交';
        return false;
      } finally {
        if (currentGeneration === generation) pending = undefined;
      }
    })();
    pending = work;
    return work;
  }

  watch(
    key,
    () => {
      generation += 1;
      clearTimeout(timer);
      controller?.abort();
      pending = undefined;
      result.value = null;
      error.value = '';
      status.value = key.value ? 'waiting' : 'idle';
      if (key.value)
        timer = setTimeout(() => {
          void run();
        }, 700);
    },
    { immediate: true, flush: 'sync' },
  );

  onScopeDispose(() => {
    generation += 1;
    clearTimeout(timer);
    controller?.abort();
  });

  return {
    result,
    status,
    error,
    retry: run,
    ensureValid: () =>
      status.value === 'passed' ? Promise.resolve(true) : run(),
  };
}
