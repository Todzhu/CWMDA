import type { StepSchemasResponse } from '#/api/sc-pipeline';

import { getStepSchemasApi } from '#/api/sc-pipeline';

let cachedRemoteSchemas: null | StepSchemasResponse = null;
let remoteSchemasPromise: null | Promise<null | StepSchemasResponse> = null;

/**
 * 拉取后端权威步骤参数 Schema 与 CellTypist 模型列表（进程内缓存，404/网络失败优雅降级）
 */
export async function loadRemoteStepSchemas(): Promise<null | StepSchemasResponse> {
  if (cachedRemoteSchemas) return cachedRemoteSchemas;
  if (!remoteSchemasPromise) {
    remoteSchemasPromise = getStepSchemasApi()
      .then((res) => {
        if (res && typeof res === 'object') {
          cachedRemoteSchemas = res;
          return res;
        }
        return null;
      })
      .catch(() => null)
      .finally(() => {
        remoteSchemasPromise = null;
      });
  }
  return remoteSchemasPromise;
}

export function resetRemoteStepSchemasCache() {
  cachedRemoteSchemas = null;
  remoteSchemasPromise = null;
}
