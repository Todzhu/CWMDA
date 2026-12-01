import { describe, expect, it } from 'vitest';

import {
  buildNextReportForm,
  getMissingRequiredFields,
  isReportDraftMeaningful,
} from './report-create';

const completeForm = {
  project_type: 'proteomics' as const,
  project_name: '肺癌蛋白组项目',
  project_id: 'REP-20260812-100001',
  report_date: '2026-08-12',
  client_org: '示例医院',
  client_name: '张老师',
  remark: '优先交付',
  case_name: 'Tumor',
  n_case: 5,
  control_name: 'Normal',
  n_control: 5,
};

describe('report create form helpers', () => {
  it('returns required fields that still need attention', () => {
    expect(
      getMissingRequiredFields({
        ...completeForm,
        project_name: ' ',
        client_name: '',
        n_case: 0,
      }),
    ).toEqual(['project_name', 'client_name', 'n_case']);
  });

  it('builds the next high-frequency form while preserving reusable values', () => {
    const next = buildNextReportForm(
      completeForm,
      'REP-20260812-100002',
      '2026-08-13',
    );

    expect(next).toEqual({
      ...completeForm,
      project_name: '',
      project_id: 'REP-20260812-100002',
      report_date: '2026-08-13',
      remark: '',
    });
  });

  it('does not treat untouched defaults as a meaningful draft', () => {
    expect(
      isReportDraftMeaningful({
        ...completeForm,
        project_name: '',
        client_org: '',
        client_name: '',
        remark: '',
        case_name: 'A',
        n_case: 5,
        control_name: 'B',
        n_control: 5,
      }),
    ).toBe(false);

    expect(isReportDraftMeaningful(completeForm)).toBe(true);
  });
});
