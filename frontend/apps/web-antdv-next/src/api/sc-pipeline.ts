import type {
  PipelineState,
  PipelineStatusPayload,
  StepPayload,
} from '#/views/scPipeline/types/pipeline';

/**
 * scPipeline API 模块
 */
import { requestClient } from '#/api/request';

const API_PREFIX = '/api/v1/sc-pipeline';
// 曾被反向代理错误返回 301 的集合地址需要新 URL，绕开浏览器持久化的跳转缓存。
const PIPELINE_COLLECTION_URL = `${API_PREFIX}?v=20261016`;
const PIPELINE_FILE_URL_RE =
  /^\/api\/v1\/sc-pipeline\/(\d+)\/files\/([^?#]+)(?:\?[^#]*)?$/;
const PIPELINE_CREATE_TIMEOUT = 5 * 60 * 1000;

// ========== 类型定义 ==========

export interface CreatePipelineData {
  name: string;
  description?: string;
  species?: string;
  tissue?: string;
  project_id?: string;
  project_info?: Record<string, unknown>;
  data_path?: string;
  is_multi_sample?: boolean;
}

export interface UpdatePipelineData {
  name?: string;
  description?: string;
  species?: string;
  data_path?: string;
}

export interface SourceProjectSample {
  sample: string;
  path: string;
  matrix_path: string;
  valid: boolean;
  missing_files: string[];
  has_metrics_summary: boolean;
  has_web_summary: boolean;
  error?: null | string;
}

export interface SourceProject {
  project_id: string;
  path: string;
  sample_count: number;
  valid_sample_count: number;
  valid: boolean;
  samples: SourceProjectSample[];
  excluded_samples?: SourceProjectSample[];
}

export interface MarkerDictItem {
  cell_type: string;
  organism: string;
  markers: string[];
}

export interface CellTypistModelItem {
  filename: string;
  id: string;
  organism: string;
  source: string;
  version: string;
}

export interface StepSchemasResponse {
  aliases: Record<string, Record<string, string>>;
  celltypist_models: CellTypistModelItem[];
  steps: Record<string, Record<string, unknown>>;
}

export interface PipelineResultFile {
  directory: string;
  download_url: string;
  kind: string;
  modified_at: string;
  name: string;
  path: string;
  preview_url?: null | string;
  size: number;
}

export interface PipelineResultFilesResponse {
  files: PipelineResultFile[];
}

export interface PipelineEventHandlers {
  onEnd?: () => void;
  onError?: (error: unknown) => void;
  onPipeline?: (data: any) => Promise<void> | void;
}

// ========== Pipeline API ==========

/** 获取后端权威步骤参数 Schema 与已登记 CellTypist 模型列表 */
export async function getStepSchemasApi() {
  return requestClient.get<StepSchemasResponse>(`${API_PREFIX}/step-schemas`);
}

/** 创建分析项目 */
export async function createPipelineApi(data: CreatePipelineData) {
  return requestClient.post<{ id: number }>(PIPELINE_COLLECTION_URL, data, {
    timeout: PIPELINE_CREATE_TIMEOUT,
  });
}

/** 获取项目列表 */
export interface PipelinePageQuery {
  page?: number;
  page_size?: number;
  keyword?: string;
  status?: string;
  step_type?: string;
  species?: string;
  report?: string;
}

export async function listPipelinePageApi(params: PipelinePageQuery = {}) {
  const res = await requestClient.get<
    | PipelineState[]
    | {
        items: PipelineState[];
        page: number;
        page_size: number;
        total: number;
      }
  >(PIPELINE_COLLECTION_URL, { params });
  if (Array.isArray(res)) {
    const page = params.page || 1;
    const pageSize = params.page_size || 20;
    const kw = (params.keyword || '').trim().toLowerCase();
    const filtered = res.filter((item) => {
      if (params.status && item.status !== params.status) return false;
      if (params.species && item.species !== params.species) return false;
      if (!kw) return true;
      return (
        String(item.name || '')
          .toLowerCase()
          .includes(kw) ||
        String(item.id || '')
          .toLowerCase()
          .includes(kw)
      );
    });
    const start = (page - 1) * pageSize;
    return {
      items: filtered.slice(start, start + pageSize),
      total: filtered.length,
      page,
      page_size: pageSize,
    };
  }
  return res;
}

export async function listPipelinesApi(keyword?: string) {
  return (await listPipelinePageApi({ page_size: 100, keyword })).items;
}

/** 获取项目详情 */
export async function getPipelineApi(id: number | string) {
  return requestClient.get<PipelineState>(`${API_PREFIX}/${id}`);
}

export async function getPipelineStatusApi(id: number | string) {
  return requestClient.get<PipelineStatusPayload>(`${API_PREFIX}/${id}/status`);
}

/** 更新项目信息 */
export async function updatePipelineApi(
  id: number | string,
  data: UpdatePipelineData,
) {
  return requestClient.put<null>(`${API_PREFIX}/${id}`, data);
}

/** 删除项目 */
export async function deletePipelineApi(id: number | string) {
  return requestClient.delete<null>(`${API_PREFIX}/${id}`);
}

/** 获取服务器上的可用 CellRanger 项目 */
export async function listSourceProjectsApi(params?: {
  keyword?: string;
  limit?: number;
}) {
  return requestClient.get<SourceProject[]>(`${API_PREFIX}/source-projects`, {
    params,
  });
}

/** 获取常见细胞类型 Marker */
export async function getMarkerDictApi(organism?: string) {
  return requestClient.get<MarkerDictItem[]>(`${API_PREFIX}/marker-dict`, {
    params: organism ? { organism } : {},
  });
}

/** 获取分析结果输出文件列表 */
export async function listPipelineResultFilesApi(id: number | string) {
  return requestClient.get<PipelineResultFilesResponse>(
    `${API_PREFIX}/${id}/files-tree`,
  );
}

/** 通过认证请求加载结果图片，避免 img 请求丢失 Authorization。 */
export async function getPipelineResultImageApi(
  url: string,
  signal?: AbortSignal,
) {
  if (!/^\/api\/v1\/sc-pipeline\/\d+\/files\//.test(url)) {
    throw new Error('无效的结果图片地址');
  }
  const blob = await requestClient.get<Blob>(url, {
    responseType: 'blob',
    responseReturn: 'body',
    signal,
  });
  if (!blob.type.startsWith('image/')) {
    throw new Error('结果文件不是图片');
  }
  return blob;
}

/** 通过认证请求读取结果文件；原始文件地址不能直接用于浏览器下载或预览。 */
export async function getPipelineResultFileApi(
  url: string,
  signal?: AbortSignal,
) {
  if (!PIPELINE_FILE_URL_RE.test(url)) {
    throw new Error('无效的结果文件地址');
  }
  return requestClient.get<Blob>(url, {
    responseType: 'blob',
    responseReturn: 'body',
    signal,
  });
}

export interface PipelineDownloadTicket {
  download_url: string;
}

/** 只传文件路径给后端，由后端校验所有权后签发短时下载地址。 */
export async function createPipelineFileDownloadTicketApi(url: string) {
  const match = PIPELINE_FILE_URL_RE.exec(url);
  if (!match) throw new Error('无效的结果文件地址');
  const version = new URL(url, 'https://pipeline.local').searchParams.get(
    'version',
  );
  return requestClient.post<PipelineDownloadTicket>(
    `${API_PREFIX}/${match[1]}/file-download-ticket`,
    { file_path: decodeURIComponent(match[2]!), ...(version ? { version } : {}) },
  );
}

export async function preparePipelineResultsDownloadApi(id: number | string) {
  return requestClient.post<PipelineDownloadTicket>(
    `${API_PREFIX}/${id}/download-results-ticket`,
    undefined,
    { timeout: 10 * 60 * 1000 },
  );
}

/** 监听流程状态事件。失败时调用方可回退到普通轮询。 */
export async function streamPipelineEventsApi(
  id: number | string,
  handlers: PipelineEventHandlers,
  signal?: AbortSignal,
) {
  let buffer = '';
  let pending = Promise.resolve();
  await requestClient.requestSSE(`${API_PREFIX}/${id}/events`, undefined, {
    method: 'GET',
    signal,
    onMessage: (chunk) => {
      buffer += chunk;
      let separatorIndex = buffer.indexOf('\n\n');
      while (separatorIndex >= 0) {
        const frame = buffer.slice(0, separatorIndex);
        buffer = buffer.slice(separatorIndex + 2);
        pending = pending.then(() => handlePipelineEventFrame(frame, handlers));
        separatorIndex = buffer.indexOf('\n\n');
      }
    },
    onEnd: () => {
      void pending.then(() => handlers.onEnd?.());
    },
  });
  await pending;
}

const handlePipelineEventFrame = async (
  frame: string,
  handlers: PipelineEventHandlers,
) => {
  const lines = frame.split(/\r?\n/);
  const eventType = lines
    .find((line) => line.startsWith('event:'))
    ?.slice('event:'.length)
    .trim();
  const data = lines
    .filter((line) => line.startsWith('data:'))
    .map((line) => line.slice('data:'.length).trimStart())
    .join('\n');

  if (!data) return;

  try {
    const payload = JSON.parse(data);
    if (eventType === 'error') {
      handlers.onError?.(payload);
      return;
    }
    if (eventType === 'pipeline') {
      await handlers.onPipeline?.(payload);
    }
  } catch (error) {
    handlers.onError?.(error);
  }
};

// ========== Step API ==========

/** 获取步骤详情 */
export async function getStepApi(
  pipelineId: number | string,
  stepIndex: number,
) {
  return requestClient.get<StepPayload>(
    `${API_PREFIX}/${pipelineId}/step/${stepIndex}`,
  );
}

/** 执行分析步骤 */
export async function runStepApi(
  pipelineId: number | string,
  stepIndex: number,
  params: Record<string, unknown> = {},
) {
  return requestClient.post<{ message: string; step_id: number }>(
    `${API_PREFIX}/${pipelineId}/step/${stepIndex}/run`,
    { params },
  );
}

/** 取消正在执行的分析步骤 */
export async function cancelStepApi(
  pipelineId: number | string,
  stepIndex: number,
) {
  return requestClient.post<{ step_index: number; status: string }>(
    `${API_PREFIX}/${pipelineId}/step/${stepIndex}/cancel`,
  );
}

/** 保存单细胞流程结果文件到我的数据 */
export async function savePipelineToMyDataApi(
  pipelineId: number | string,
  data?: { file_paths?: string[]; folder_name?: string; parent_id?: number },
) {
  return requestClient.post<{
    folder_id: number;
    folder_name: string;
    saved_count: number;
    total_size: number;
  }>(`${API_PREFIX}/${pipelineId}/save-to-mydata`, data ?? {});
}
