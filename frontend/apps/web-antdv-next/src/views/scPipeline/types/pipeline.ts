/**
 * 单细胞分析流程类型定义
 */

// ========== 步骤类型枚举 ==========
export type StepType =
  | 'data_load'       // ① 数据导入
  | 'cell_filter'     // ② 细胞过滤
  | 'cluster'         // ③ 降维聚类
  | 'marker_gene'     // ④ Marker Gene
  | 'cell_annotation' // ⑤ 细胞注释
  | 'report';         // ⑥ 报告生成

export const STEP_ORDER: StepType[] = [
  'data_load',
  'cell_filter',
  'cluster',
  'marker_gene',
  'cell_annotation',
  'report',
];

export const STEP_LABELS: Record<StepType, string> = {
  data_load: '数据导入',
  cell_filter: '细胞过滤',
  cluster: '降维聚类',
  marker_gene: 'Marker Gene',
  cell_annotation: '细胞注释',
  report: '报告生成',
};

// ========== 步骤状态 ==========
export type StepStatus = 'pending' | 'queued' | 'running' | 'completed' | 'error' | 'skipped';

export const isStepBusy = (status: string | undefined) => status === 'queued' || status === 'running';

// ========== 结果类型 ==========
export interface StepResult {
  annotation_provenance?: {
    database?: string;
    method?: string;
    resource_version?: string;
    fallback_reason?: string;
    score_metric?: string;
  };
  /** 统计数据 */
  stats?: Record<string, number | string>;
  /** 图片路径 */
  images?: Record<string, string>;
  /** 表格数据 */
  tables?: Record<string, { columns: string[]; data: Record<string, unknown>[] }>;
  /** 输出文件 */
  files?: Array<{ name: string; path: string; type?: string }>;
  /** 运行日志 */
  logs?: string[];
  /** 消息提示 */
  message?: string;
}

// ========== 步骤状态 ==========
export interface StepState {
  stepType: StepType;
  status: StepStatus;
  params: Record<string, unknown>;
  result?: StepResult;
  errorMessage?: string;
  taskId?: null | string;
  resultVersion?: null | string;
  completedAt?: null | string;
}

// ========== 流程状态 ==========
export type PipelineStatus = 'created' | 'queued' | 'running' | 'in_progress' | 'paused' | 'completed' | 'error';

export interface PipelineStatusPayload {
  id: number | string;
  partial: true;
  status: PipelineStatus;
  current_step: number;
  updated_at: string;
  steps: Array<{
    step_index: number;
    step_type: StepType;
    status: StepStatus;
    task_id: null | string;
    result_version: null | string;
    error_message?: null | string;
    completed_at?: null | string;
    logs?: string[];
    log_reset?: boolean;
  }>;
}

export interface StepPayload {
  step_type: StepType;
  status: StepStatus;
  params?: Record<string, unknown>;
  result_data?: StepResult;
  error_message?: null | string;
  task_id?: null | string;
  result_version?: null | string;
  completed_at?: null | string;
}

export interface SampleInfo {
  folderName: string;
  sampleName: string;
  group: string;
  enabled: boolean;
}

export interface PipelineState {
  id: string;
  name: string;
  description?: string;
  dataPath?: string;
  species?: string;
  metadata?: Record<string, unknown>;
  samples?: SampleInfo[];
  currentStep: number;
  status?: PipelineStatus;
  isMultiSample?: boolean;
  steps: StepState[];
  createdAt: Date;
  updatedAt: Date;
}

// ========== 参数 Schema ==========
export interface ParamSchemaProperty {
  type: 'string' | 'number' | 'integer' | 'boolean' | 'array';
  title?: string;
  description?: string;
  default?: unknown;
  enum?: unknown[];
  disabledEnum?: unknown[];
  minimum?: number;
  maximum?: number;
  step?: number;
  widget?: string;
  group?: string;
  required?: boolean;
}

export interface ParamSchema {
  type: 'object';
  properties: Record<string, ParamSchemaProperty>;
  order?: string[];
  required?: string[];
}

// ========== 步骤定义 ==========
export interface StepDefinition {
  stepType: StepType;
  displayName: string;
  description: string;
  icon: string;
  paramSchema: ParamSchema;
}
