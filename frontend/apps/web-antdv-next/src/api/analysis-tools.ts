import { requestClient } from '#/api/request';

/**
 * 上传临时分析文件（不进入用户文件列表）
 */
export async function uploadTempFile(file: File) {
  const formData = new FormData();
  formData.append('file', file);
  return requestClient.post<{ original_name: string; temp_path: string }>(
    '/api/v1/sys/analysis-tools/upload-temp',
    formData,
    {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 5 * 60 * 1000,
    },
  );
}

export interface RdsPreviewColumn {
  examples: string | string[];
  n_unique: number;
  name: string;
  type: string;
  values?: null | string[];
}

export interface RdsPreviewResult {
  assays?: string[];
  columns: RdsPreviewColumn[];
  n_cells: number;
  n_columns: number;
  n_genes: number;
}

/**
 * 预览 RDS / RData / H5AD 文件元数据
 */
export async function previewRdsApi(fileUrl: string) {
  return requestClient.post<RdsPreviewResult>(
    '/api/v1/sys/analysis-tools/tools/preview-rds',
    { file_url: fileUrl },
    { timeout: 600_000 },
  );
}

export interface AnalysisTool {
  id: number;
  title: string;
  description: null | string;
  icon: null | string;
  color: null | string;
  omics_category: string;
  func_category: null | string;
  views: number;
  stars: number;
  status: number;
  sort: number;
  // 配置驱动字段
  input_schema: null | Record<string, unknown>;
  param_schema: null | Record<string, unknown>;
  output_config: null | Record<string, unknown>;
  runner_type: null | string;
  script_path: null | string;
  // 运行环境配置
  env_type: null | string;
  env_config: null | Record<string, unknown>;
  // 辅助功能配置
  guide_doc: null | string; // 使用指南文档（Markdown 或 URL）
  video_url: null | string; // 视频教程链接
  example_data: ExampleDataConfig[] | null; // 示例数据配置
  // 执行行为配置
  is_long_running?: boolean; // 提交后是否跳转任务中心
  created_time: string;
  updated_time: null | string;
}

// 示例数据配置
export interface ExampleDataConfig {
  key: string; // 对应 input_schema 中的 file key
  name: string; // 示例数据名称
  url: string; // 下载/加载 URL
  description?: string; // 描述
}

export interface AnalysisToolListResponse {
  items: AnalysisTool[];
  total: number;
}

export interface AnalysisToolListParams {
  search?: string;
  omics?: string;
  func?: string[];
  page?: number;
  size?: number;
}

/**
 * 获取分析工具列表
 */
export async function getAnalysisToolList(params?: AnalysisToolListParams) {
  // 需要手动序列化 func 数组参数，FastAPI 期望 func=a&func=b 格式
  const searchParams = new URLSearchParams();

  if (params?.page) {
    searchParams.append('page', String(params.page));
  }
  if (params?.size) {
    searchParams.append('size', String(params.size));
  }
  if (params?.search) {
    searchParams.append('search', params.search);
  }
  if (params?.omics) {
    searchParams.append('omics', params.omics);
  }
  if (params?.func && params.func.length > 0) {
    params.func.forEach((f) => searchParams.append('func', f));
  }

  const queryString = searchParams.toString();
  const url = queryString
    ? `/api/v1/sys/analysis-tools?${queryString}`
    : '/api/v1/sys/analysis-tools';

  return requestClient.get<AnalysisToolListResponse>(url);
}

/**
 * 获取分析工具详情
 */
export async function getAnalysisTool(id: number) {
  return requestClient.get<AnalysisTool>(`/api/v1/sys/analysis-tools/${id}`);
}

export interface AnalysisToolCategories {
  omics: string[];
  func: string[];
}

/**
 * 获取分析工具分类列表
 */
export async function getAnalysisToolCategories() {
  return requestClient.get<AnalysisToolCategories>(
    '/api/v1/sys/analysis-tools/categories',
  );
}

// ========== 管理端 API ==========

export interface CloudToolCreateParams {
  title: string;
  omics_category: string;
  description?: null | string;
  icon?: null | string;
  color?: null | string;
  func_category?: null | string;
  status?: number;
  sort?: number;
  // 配置驱动字段
  input_schema?: null | Record<string, unknown>;
  param_schema?: null | Record<string, unknown>;
  output_config?: null | Record<string, unknown>;
  runner_type?: null | string;
  script_path?: null | string;
  // 运行环境配置
  env_type?: null | string;
  env_config?: null | Record<string, unknown>;
  // 辅助功能配置
  guide_doc?: null | string;
  video_url?: null | string;
  example_data?: ExampleDataConfig[] | null;
  is_long_running?: boolean;
}

export interface CloudToolUpdateParams {
  title?: string;
  omics_category?: string;
  description?: null | string;
  icon?: null | string;
  color?: null | string;
  func_category?: null | string;
  status?: number;
  sort?: number;
  // 配置驱动字段
  input_schema?: null | Record<string, unknown>;
  param_schema?: null | Record<string, unknown>;
  output_config?: null | Record<string, unknown>;
  runner_type?: null | string;
  script_path?: null | string;
  // 运行环境配置
  env_type?: null | string;
  env_config?: null | Record<string, unknown>;
  // 辅助功能配置
  guide_doc?: null | string;
  video_url?: null | string;
  example_data?: ExampleDataConfig[] | null;
  // 执行行为配置
  is_long_running?: boolean;
}

export interface CloudToolListParams {
  search?: string;
  omics?: string;
  status?: number;
  page?: number;
  size?: number;
}

/**
 * 获取云端工具列表（管理端）
 */
export async function getCloudToolListApi(params?: CloudToolListParams) {
  return requestClient.get<AnalysisToolListResponse>(
    '/api/v1/sys/cloud-tools',
    { params },
  );
}

/**
 * 创建云端工具
 */
export async function createCloudToolApi(data: CloudToolCreateParams) {
  return requestClient.post('/api/v1/sys/cloud-tools', data);
}

/**
 * 更新云端工具
 */
export async function updateCloudToolApi(
  id: number,
  data: CloudToolUpdateParams,
) {
  return requestClient.put(`/api/v1/sys/cloud-tools/${id}`, data);
}

/**
 * 删除云端工具
 */
export async function deleteCloudToolApi(id: number) {
  return requestClient.delete(`/api/v1/sys/cloud-tools/${id}`);
}

/**
 * 上传工具图标
 */
export async function uploadToolIconApi(file: File) {
  const formData = new FormData();
  formData.append('file', file);
  return requestClient.post<{ url: string }>(
    '/api/v1/sys/files/upload',
    formData,
    {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    },
  );
}

// ========== 分析任务执行 API ==========

export interface ExecuteToolRequest {
  task_name?: string; // 用户自定义任务名称
  files: Record<string, null | number>;
  file_contents: Record<string, string>;
  file_urls?: Record<string, string>; // 二进制文件URL（示例数据等）
  params: Record<string, unknown>;
}

export interface ExecuteToolResponse {
  task_id: number;
  status: string;
  message: string;
  is_long_running: boolean;
}

export interface KnockoutPreflightResult {
  passed: boolean;
  code: string;
  message: string;
  gene: string;
  gene_present?: boolean;
  n_cells_original?: number;
  n_cells_selected?: number;
  n_cells?: number;
  expressing_cells?: number;
  expression_percent?: number;
  total_counts?: number;
  min_cells?: number;
  sampled?: boolean;
  by_celltype?: Array<{ name: string; n_cells: number; expressing_cells: number }>;
  suggestions: string[];
  warnings: string[];
}

export async function preflightAnalysisTool(
  toolId: number,
  data: ExecuteToolRequest,
  signal?: AbortSignal,
) {
  return requestClient.post<KnockoutPreflightResult>(
    `/api/v1/sys/analysis-tools/${toolId}/preflight`,
    data,
    { signal, timeout: 150_000 },
  );
}

export interface TaskStatusResponse {
  id: number;
  status: 'cancelled' | 'cancelling' | 'completed' | 'failed' | 'pending' | 'running';
  task_name: null | string;
  tool_name: null | string;
  tool_id: number;
  progress: number;
  output_dir: null | string;
  error_message: null | string;
  input_params: null | Record<string, unknown>;
  input_files: null | Record<string, null | number>;
  created_at: string;
  started_at: null | string;
  completed_at: null | string;
}

export interface TaskListResponse {
  items: TaskStatusResponse[];
  total: number;
  page: number;
  page_size: number;
}

export interface TaskListParams {
  status?: string;
  page?: number;
  page_size?: number;
}

/**
 * 执行分析工具
 */
export async function executeAnalysisTool(
  toolId: number,
  data: ExecuteToolRequest,
) {
  const fileUrls = { ...data.file_urls };
  // Multipart keeps edited tables out of the JSON request size limit.
  for (const [key, content] of Object.entries(data.file_contents)) {
    if (!content) continue;
    const uploaded = await uploadTempFile(
      new File([content], `${key}.csv`, { type: 'text/plain;charset=utf-8' }),
    );
    if (!uploaded.temp_path) {
      throw new Error(`文件 ${key} 上传失败：服务器未返回临时文件路径`);
    }
    fileUrls[key] = uploaded.temp_path;
  }
  return requestClient.post<ExecuteToolResponse>(
    `/api/v1/sys/analysis-tools/${toolId}/execute`,
    { ...data, file_contents: {}, file_urls: fileUrls },
  );
}

/**
 * 查询任务列表
 */
export async function getTaskList(params?: TaskListParams) {
  return requestClient.get<TaskListResponse>(
    '/api/v1/sys/analysis-tools/tasks',
    { params },
  );
}

/**
 * 查询任务状态
 */
export async function getTaskStatus(taskId: number) {
  return requestClient.get<TaskStatusResponse>(
    `/api/v1/sys/analysis-tools/tasks/${taskId}`,
  );
}

/**
 * 获取任务结果文件 URL
 */
export function getTaskFileUrl(taskId: number, filePath: string) {
  return `/api/v1/sys/analysis-tools/tasks/${taskId}/files/${filePath}`;
}

/**
 * 打包下载任务全部结果文件 ZIP
 */
export async function downloadAllTaskFiles(taskId: number) {
  return requestClient.get<Blob>(
    `/api/v1/sys/analysis-tools/tasks/${taskId}/download-all`,
    {
      responseType: 'blob',
      responseReturn: 'body',
      timeout: 10 * 60 * 1000,
    },
  );
}

/**
 * 删除任务
 */
export async function deleteTask(taskId: number) {
  return requestClient.delete(`/api/v1/sys/analysis-tools/tasks/${taskId}`);
}

/**
 * 批量删除任务
 */
export async function deleteTasksBatch(ids: number[]) {
  const params = new URLSearchParams();
  ids.forEach((id) => params.append('ids', String(id)));
  return requestClient.delete(
    `/api/v1/sys/analysis-tools/tasks/batch?${params.toString()}`,
  );
}

/**
 * 获取任务输入数据（用于回填表格）
 */
export async function getTaskInputData(taskId: number) {
  return requestClient.get<{
    file_contents: Record<string, string>;
    input_params: Record<string, unknown>;
  }>(`/api/v1/sys/analysis-tools/tasks/${taskId}/input-data`);
}

/**
 * 任务结果文件信息
 */
export interface TaskFile {
  name: string;
  size: number;
  type: 'image' | 'table' | 'pdf' | 'binary';
}

/**
 * 获取任务结果文件列表
 */
export async function getTaskFiles(taskId: number) {
  return requestClient.get<TaskFile[]>(
    `/api/v1/sys/analysis-tools/tasks/${taskId}/result-files`,
  );
}

/**
 * 取消运行中或等待中的分析任务
 */
export async function cancelTask(taskId: number) {
  return requestClient.post<{ id: number; status: 'cancelled' | 'cancelling' }>(
    `/api/v1/sys/analysis-tools/tasks/${taskId}/cancel`,
  );
}

export interface SaveTaskFilesParams {
  file_names?: string[];
  folder_name?: string;
  parent_id?: null | number;
}

/**
 * 将分析任务结果文件保存到我的数据
 */
export async function saveTaskFilesToMyData(
  taskId: number,
  data: SaveTaskFilesParams = {},
) {
  return requestClient.post<{
    folder_id: number;
    folder_name: string;
    saved_count: number;
    total_size: number;
  }>(`/api/v1/sys/analysis-tools/tasks/${taskId}/save-to-mydata`, data);
}

export interface TaskSummaryResponse {
  total: number;
  pending: number;
  running: number;
  completed: number;
  failed: number;
  cancelled: number;
  cancelling: number;
  recent_tasks: TaskStatusResponse[];
}

/**
 * 获取当前用户任务概览统计与最近任务
 */
export async function getTaskSummary(recentLimit = 5) {
  return requestClient.get<TaskSummaryResponse>(
    '/api/v1/sys/analysis-tools/tasks/summary',
    { params: { recent_limit: recentLimit } },
  );
}

/**
 * 上传工具示例数据文件（管理员接口）
 */
export async function uploadToolExampleApi(file: File) {
  const formData = new FormData();
  formData.append('file', file);
  return requestClient.post<{
    filename: string;
    size: number;
    url: string;
  }>('/api/v1/sys/cloud-tools/example-upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 5 * 60 * 1000,
  });
}
