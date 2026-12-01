import { requestClient } from '#/api/request';

const REPORT_DOWNLOAD_TIMEOUT = 5 * 60 * 1000;

export interface CreateReportJobData {
  project_type: 'metabolism' | 'proteomics' | 'ptm' | 'rnaseq';
  project_name: string;
  project_id: string;
  report_date: string;
  client_org: string;
  client_name: string;
  remark?: string;
  case_name: string;
  n_case: number;
  control_name: string;
  n_control: number;
}

export interface ReportJobItem {
  id: number;
  user_id?: number;
  project_type: string;
  project_name: string;
  project_id: string;
  report_date?: null | string;
  client_org: string;
  client_name: string;
  remark?: null | string;
  case_name: null | string;
  n_case: null | number;
  control_name: null | string;
  n_control: null | number;
  status:
    | 'cancelled'
    | 'cancelling'
    | 'completed'
    | 'failed'
    | 'pending'
    | 'running';
  output_dir: string;
  report_html_path?: null | string;
  error_message?: null | string;
  task_id?: null | string;
  created_time: string;
  updated_time?: null | string;
  completed_at?: null | string;
  report_url?: null | string;
  pdf_ready?: boolean;
  single_cell_qc?: null | SingleCellQcDetail;
  single_cell_sample_count?: null | number;
}

export interface SingleCellQcSample {
  sample_id: string;
  valid: boolean;
  pair_count: number;
  lane_count: number;
  total_size: number;
  r1_read_lengths: number[];
  r2_read_lengths: number[];
  errors: string[];
}

export interface SingleCellQcSamplesResponse {
  project_no: string;
  sample_count: number;
  valid_sample_count: number;
  total_size: number;
  samples: SingleCellQcSample[];
}

export interface CreateSingleCellQcJobData {
  main_project_no: string;
  report_no: string;
  report_title: string;
  report_date: string;
  project_name: string;
  client_org: string;
  client_name: string;
  species: string;
  platform: string;
  selected_samples: string[];
  remark?: string;
}

export interface SingleCellQcDetail {
  report_no: string;
  report_title: string;
  main_project_no: string;
  species: string;
  platform: string;
  stage: string;
  current_sample?: null | string;
  completed_samples: number;
  total_samples: number;
  samples: Array<{
    error_message?: null | string;
    execution_order: number;
    sample_id: string;
    status: string;
  }>;
}

export interface ReportJobListResponse {
  items: ReportJobItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface ReportJobListParams {
  page?: number;
  page_size?: number;
  status?: string;
}

export async function createReportJobApi(data: CreateReportJobData) {
  return requestClient.post<{ id: number; status: string }>(
    '/api/v1/sys/reporting/jobs',
    data,
  );
}

export async function searchSingleCellProjectsApi(keyword: string) {
  return requestClient.get<{ items: Array<{ project_no: string }> }>(
    '/api/v1/sys/reporting/single-cell/projects',
    { params: { keyword, limit: 20 } },
  );
}

export async function scanSingleCellSamplesApi(projectNo: string) {
  return requestClient.get<SingleCellQcSamplesResponse>(
    `/api/v1/sys/reporting/single-cell/projects/${encodeURIComponent(projectNo)}/samples`,
  );
}

export async function checkSingleCellReportNoApi(reportNo: string) {
  return requestClient.get<{ available: boolean }>(
    `/api/v1/sys/reporting/single-cell/report-numbers/${encodeURIComponent(reportNo)}/available`,
  );
}

export async function createSingleCellQcJobApi(
  data: CreateSingleCellQcJobData,
) {
  return requestClient.post<{ id: number; status: string }>(
    '/api/v1/sys/reporting/single-cell/jobs',
    data,
  );
}

export async function listReportJobsApi(params?: ReportJobListParams) {
  return requestClient.get<ReportJobListResponse>(
    '/api/v1/sys/reporting/jobs',
    { params },
  );
}

export async function getReportJobApi(id: number | string) {
  return requestClient.get<ReportJobItem>(`/api/v1/sys/reporting/jobs/${id}`);
}

export async function deleteReportJobApi(id: number | string) {
  return requestClient.delete(`/api/v1/sys/reporting/jobs/${id}`);
}

export async function cancelReportJobApi(id: number | string) {
  return requestClient.post<{ id: number; status: string }>(
    `/api/v1/sys/reporting/jobs/${id}/cancel`,
  );
}

export async function retryReportJobApi(id: number | string) {
  return requestClient.post<{ id: number; status: string }>(
    `/api/v1/sys/reporting/jobs/${id}/retry`,
  );
}

export async function getReportHtmlApi(
  id: number | string,
  filePath = 'report.html',
) {
  return requestClient.get<string>(getReportFileUrl(id, filePath), {
    responseReturn: 'body',
    responseType: 'text',
    timeout: REPORT_DOWNLOAD_TIMEOUT,
  });
}

export async function downloadReportPdfResponseApi(id: number | string) {
  return requestClient.download<{
    data: Blob;
    headers?: Record<string, string>;
  }>(getReportPdfUrl(id), {
    responseReturn: 'raw',
    timeout: REPORT_DOWNLOAD_TIMEOUT,
  });
}

export function getReportFileUrl(
  id: number | string,
  filePath = 'report.html',
) {
  const normalized = filePath.replace(/^\/+/, '');
  return `/api/v1/sys/reporting/jobs/${id}/report/${normalized}`;
}

export function getReportPdfUrl(id: number | string) {
  return `/api/v1/sys/reporting/jobs/${id}/report.pdf`;
}
