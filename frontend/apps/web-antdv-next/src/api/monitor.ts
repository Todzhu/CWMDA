import { requestClient } from './request';

export interface ServerCpuInfo {
  current_freq: number;
  logical_num: number;
  max_freq: number;
  min_freq: number;
  physical_num: number;
  usage: number;
}

export interface ServerMemInfo {
  free: number;
  total: number;
  usage: number;
  used: number;
}

export interface ServerSysInfo {
  arch: string;
  ip: string;
  name: string;
  os: string;
}

export interface ServerDiskInfo {
  device: string;
  dir: string;
  free: string;
  total: string;
  type: string;
  usage: string;
  used: string;
}

export interface ServerServiceInfo {
  cpu_usage: string;
  elapsed: string;
  home: string;
  mem_free: string;
  mem_rss: string;
  mem_vms: string;
  name: string;
  startup: string;
  version: string;
}

export interface ServerMonitorResult {
  cpu: ServerCpuInfo;
  disk: ServerDiskInfo[];
  mem: ServerMemInfo;
  service: ServerServiceInfo;
  sys: ServerSysInfo;
}

export interface RedisCommandStatItem {
  name: string;
  value: number | string;
}

export interface RedisMonitorResult {
  info: Record<string, any>;
  stats: RedisCommandStatItem[];
}

export interface OnlineMonitorResult {
  id: number;
  session_uuid: string;
  username: string;
  nickname: string;
  ip: string;
  os: string;
  browser: string;
  device: string;
  status: number;
  last_login_time: string;
  expire_time: string;
  expires_time?: number;
}

export interface MonitorOnlineParams {
  username?: string;
}

export interface KickOutOnlineParams {
  session_uuid: string;
}

export interface UserStatsOverview {
  enabled_users: number;
  today_active_users: number;
  today_analysis_tasks: number;
  today_failed_jobs: number;
  today_logins: number;
  today_reports: number;
  today_sc_pipelines: number;
  total_storage_bytes: number;
  total_storage_text: string;
  total_users: number;
  week_active_users: number;
}

export interface UserStatsTrendItem {
  active_users: number;
  analysis_tasks: number;
  date: string;
  logins: number;
  reports: number;
  sc_pipelines: number;
}

export interface UserStatsRankingItem {
  nickname: string;
  user_id?: number;
  username: string;
  value: number;
  value_text?: string;
}

export interface UserStatsRankings {
  analysis_task: UserStatsRankingItem[];
  login: UserStatsRankingItem[];
  report: UserStatsRankingItem[];
  sc_pipeline: UserStatsRankingItem[];
  storage: UserStatsRankingItem[];
}

export interface UserStatsUserItem {
  analysis_task_count: number;
  file_count: number;
  is_staff: boolean;
  is_superuser: boolean;
  join_time?: string;
  last_active_time?: string;
  last_login_time?: string;
  login_count: number;
  nickname: string;
  operation_count: number;
  report_count: number;
  sc_pipeline_count: number;
  status: number;
  storage_bytes: number;
  storage_text: string;
  user_id: number;
  username: string;
}

export interface UserStatsUsersResult {
  items: UserStatsUserItem[];
  page: number;
  page_size: number;
  total: number;
}

export async function getServerMonitorApi() {
  return requestClient.get<ServerMonitorResult>('/api/v1/monitors/server');
}

export async function getRedisMonitorApi() {
  return requestClient.get<RedisMonitorResult>('/api/v1/monitors/redis');
}

export async function getOnlineMonitorApi(params: MonitorOnlineParams) {
  return requestClient.get<OnlineMonitorResult[]>('/api/v1/monitors/sessions', {
    params,
  });
}

export async function kickOutOnlineApi(
  pk: number,
  params: KickOutOnlineParams,
) {
  return requestClient.delete(`/api/v1/monitors/sessions/${pk}`, { params });
}

export async function getUserStatsOverviewApi() {
  return requestClient.get<UserStatsOverview>(
    '/api/v1/monitors/user-stats/overview',
  );
}

export async function getUserStatsTrendsApi(params: { days: number }) {
  return requestClient.get<UserStatsTrendItem[]>(
    '/api/v1/monitors/user-stats/trends',
    {
      params,
    },
  );
}

export async function getUserStatsRankingsApi(params: {
  days: number;
  limit?: number;
}) {
  return requestClient.get<UserStatsRankings>(
    '/api/v1/monitors/user-stats/rankings',
    {
      params,
    },
  );
}

export async function getUserStatsUsersApi(params: {
  days: number;
  keyword?: string;
  page: number;
  page_size: number;
}) {
  return requestClient.get<UserStatsUsersResult>(
    '/api/v1/monitors/user-stats/users',
    {
      params,
    },
  );
}
