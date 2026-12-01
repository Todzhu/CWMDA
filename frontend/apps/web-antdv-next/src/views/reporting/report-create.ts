import type { CreateReportJobData } from '#/api/reporting';

export type RequiredReportField =
  | 'case_name'
  | 'client_name'
  | 'client_org'
  | 'control_name'
  | 'n_case'
  | 'n_control'
  | 'project_id'
  | 'project_name'
  | 'report_date';

const requiredTextFields: RequiredReportField[] = [
  'project_name',
  'project_id',
  'report_date',
  'client_org',
  'client_name',
  'case_name',
  'control_name',
];

export const requiredReportFieldLabels: Record<RequiredReportField, string> = {
  case_name: '实验组名称',
  client_name: '联系人',
  client_org: '客户单位',
  control_name: '对照组名称',
  n_case: '实验组样本数',
  n_control: '对照组样本数',
  project_id: '项目编号',
  project_name: '项目名称',
  report_date: '报告日期',
};

export function getMissingRequiredFields(
  form: CreateReportJobData,
): RequiredReportField[] {
  const missing = requiredTextFields.filter((field) => {
    const value = form[field];
    return typeof value !== 'string' || value.trim().length === 0;
  });

  if (!Number.isFinite(Number(form.n_case)) || Number(form.n_case) < 1) {
    missing.push('n_case');
  }
  if (!Number.isFinite(Number(form.n_control)) || Number(form.n_control) < 1) {
    missing.push('n_control');
  }

  return missing;
}

export function buildNextReportForm(
  current: CreateReportJobData,
  projectId: string,
  reportDate: string,
): CreateReportJobData {
  return {
    ...current,
    project_name: '',
    project_id: projectId,
    report_date: reportDate,
    remark: '',
  };
}

export function isReportDraftMeaningful(form: CreateReportJobData): boolean {
  return Boolean(
    form.project_name.trim() ||
    form.client_org.trim() ||
    form.client_name.trim() ||
    form.remark?.trim() ||
    form.case_name.trim() !== 'A' ||
    Number(form.n_case) !== 5 ||
    form.control_name.trim() !== 'B' ||
    Number(form.n_control) !== 5,
  );
}
