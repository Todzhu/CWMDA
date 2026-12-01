import type { PaginationResult } from '#/types';

import { requestClient } from '#/api/request';

export interface ProjectInfoItem {
  id: number;
  progress_id?: null | string;
  callback_url?: null | string;
  project_no?: null | string;
  project_name?: null | string;
  link_type?: null | string;
  project_contact_name?: null | string;
  project_contact_mail?: null | string;
  project_contact_phone?: null | string;
  project_manager_name?: null | string;
  project_manager_mail?: null | string;
  project_manager_phone?: null | string;
  experiment_handler_name?: null | string;
  experiment_handler_mail?: null | string;
  experiment_handler_phone?: null | string;
  project_id?: null | number;
  saler_name?: null | string;
  saler_mail?: null | string;
  saler_phone?: null | string;
  customer_company?: null | string;
  db_address?: null | string;
  report_auditor_mail?: null | string;
  report_auditor_name?: null | string;
  report_audit_phone?: null | string;
  species_abb?: null | string;
  species_eng_abb?: null | string;
  second_level_code?: null | string;
  contract_no?: null | string;
  single_cell_again_flag?: null | number;
  synced_at?: null | string;
}

export interface ProjectInfoQueryParams {
  keyword?: string;
  project_no?: string;
  project_name?: string;
  customer_company?: string;
  second_level_code?: string;
  page?: number;
  size?: number;
}

export interface ProjectInfoSecondLevelCodesResult {
  items: string[];
}

export type ProjectInfoResolveMatchType =
  | 'exact'
  | 'multiple'
  | 'none'
  | 'prefix';

export interface ProjectInfoResolveResult {
  match_type: ProjectInfoResolveMatchType;
  items: ProjectInfoItem[];
}

export interface ProjectInfoMergedField {
  value?: null | string;
  candidates: string[];
  conflicted: boolean;
}

export interface ProjectInfoMainProjectResult {
  main_project_no: string;
  matched_count: number;
  fields: Record<string, ProjectInfoMergedField>;
}

export interface ProjectInfoSyncStatus {
  cached_total: number;
  last_sync_status?: null | string;
  last_sync_total?: null | number;
  last_sync_synced?: null | number;
  last_sync_error?: null | string;
  last_sync_started_at?: null | string;
  last_sync_finished_at?: null | string;
}

export interface ProjectInfoSyncResult {
  total: number;
  synced: number;
  status: string;
}

const API_PREFIX = '/api/v1/project-info';

export async function listProjectInfoApi(params: ProjectInfoQueryParams) {
  return requestClient.get<PaginationResult<ProjectInfoItem>>(
    `${API_PREFIX}/projects`,
    { params },
  );
}

export async function listProjectInfoSecondLevelCodesApi() {
  return requestClient.get<ProjectInfoSecondLevelCodesResult>(
    `${API_PREFIX}/projects/second-level-codes`,
  );
}

export async function resolveProjectInfoApi(projectNo: string) {
  return requestClient.get<ProjectInfoResolveResult>(
    `${API_PREFIX}/projects/resolve`,
    { params: { project_no: projectNo } },
  );
}

export async function resolveMainProjectInfoApi(projectNo: string) {
  return requestClient.get<ProjectInfoMainProjectResult>(
    `${API_PREFIX}/projects/resolve-main`,
    { params: { project_no: projectNo } },
  );
}

export async function syncProjectInfoApi() {
  return requestClient.post<ProjectInfoSyncResult>(
    `${API_PREFIX}/projects/sync`,
  );
}

export async function getProjectInfoSyncStatusApi() {
  return requestClient.get<ProjectInfoSyncStatus>(
    `${API_PREFIX}/projects/sync-status`,
  );
}
