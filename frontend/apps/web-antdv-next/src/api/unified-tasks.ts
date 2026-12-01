import { requestClient } from '#/api/request';

export type UnifiedTaskDomain = 'cloud_tool' | 'report' | 'sc_pipeline';

export type UnifiedTaskStatus =
  | 'cancelled'
  | 'cancelling'
  | 'completed'
  | 'failed'
  | 'paused'
  | 'pending'
  | 'queued'
  | 'running';

export type UnifiedTaskStatusGroup = 'active' | 'all' | 'completed' | 'failed';

export interface UnifiedTaskItem {
  completed_at?: null | string;
  created_at?: null | string;
  domain: UnifiedTaskDomain;
  error_message?: null | string;
  id: number;
  meta: Record<string, unknown>;
  owner_id: number;
  progress?: null | number;
  raw_status: string;
  status: UnifiedTaskStatus;
  subtitle?: null | string;
  task_key: string;
  title: string;
  updated_at?: null | string;
}

export interface UnifiedTaskSummary {
  active_by_domain: Record<string, number>;
  active_count: number;
  completed_count: number;
  failed_count: number;
  queued_count: number;
  running_count: number;
  total_by_domain: Record<string, number>;
  total_count: number;
}

export interface UnifiedTaskListResponse {
  items: UnifiedTaskItem[];
  page: number;
  page_size: number;
  summary: UnifiedTaskSummary;
  total: number;
}

export interface UnifiedTaskQuery {
  active_first?: boolean;
  domain?: UnifiedTaskDomain;
  keyword?: string;
  page?: number;
  page_size?: number;
  scope?: 'all' | 'mine';
  status?: UnifiedTaskStatus;
  status_group?: UnifiedTaskStatusGroup;
}

export async function getUnifiedTasksApi(params?: UnifiedTaskQuery) {
  return requestClient.get<UnifiedTaskListResponse>('/api/v1/sys/tasks/unified', {
    params,
  });
}

export async function getUnifiedTaskSummaryApi(scope?: 'all' | 'mine') {
  return requestClient.get<UnifiedTaskSummary>('/api/v1/sys/tasks/unified/summary', {
    params: scope ? { scope } : undefined,
  });
}
