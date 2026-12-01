import type { VbenFormSchema } from '#/adapter/form';
import type { OnActionClickFn, VxeGridProps } from '#/adapter/vxe-table';
import type { ReportJobItem } from '#/api/reporting';

import { $t } from '@vben/locales';

const statusOptions = [
  { color: 'default', label: '等待中', value: 'pending' },
  { color: 'processing', label: '生成中', value: 'running' },
  { color: 'warning', label: '取消中', value: 'cancelling' },
  { color: 'default', label: '已取消', value: 'cancelled' },
  { color: 'success', label: '已完成', value: 'completed' },
  { color: 'error', label: '失败', value: 'failed' },
];

const projectTypeLabelMap: Record<string, string> = {
  metabolism: '代谢组学',
  proteomics: '蛋白组学',
  ptm: '修饰组学',
  rnaseq: '转录组学',
  single_cell_qc: '单细胞质控',
};

export const querySchema: VbenFormSchema[] = [
  {
    component: 'Select',
    componentProps: {
      allowClear: true,
      options: statusOptions.map(({ label, value }) => ({ label, value })),
      placeholder: '请选择',
    },
    fieldName: 'status',
    label: '任务状态',
  },
];

export function useColumns(
  onActionClick?: OnActionClickFn<ReportJobItem>,
): VxeGridProps['columns'] {
  return [
    {
      field: 'seq',
      title: $t('common.table.id'),
      type: 'seq',
      width: 60,
    },
    {
      field: 'project_name',
      title: '项目名称',
      align: 'left',
      minWidth: 180,
    },
    {
      field: 'project_id',
      title: '项目编号',
      align: 'left',
      minWidth: 180,
    },
    {
      field: 'project_type',
      title: '项目类型',
      minWidth: 110,
      formatter({ cellValue }) {
        return projectTypeLabelMap[cellValue] || cellValue;
      },
    },
    {
      field: 'grouping',
      title: '分组',
      minWidth: 180,
      formatter({ row }) {
        if (row.project_type === 'single_cell_qc') {
          return row.single_cell_sample_count
            ? `已选 ${row.single_cell_sample_count} 个样本`
            : '单细胞样本';
        }
        return `${row.case_name}(${row.n_case}) vs ${row.control_name}(${row.n_control})`;
      },
    },
    {
      field: 'status',
      title: '状态',
      width: 110,
      cellRender: {
        name: 'CellTag',
        options: statusOptions,
      },
    },
    {
      field: 'created_time',
      title: '创建时间',
      minWidth: 190,
    },
    {
      field: 'report_date',
      title: '报告日期',
      minWidth: 130,
      formatter({ cellValue }) {
        return cellValue || '-';
      },
    },
    {
      field: 'completed_at',
      title: '完成时间',
      minWidth: 190,
      formatter({ cellValue }) {
        return cellValue || '-';
      },
    },
    {
      field: 'operation',
      title: $t('common.table.operation'),
      align: 'center',
      fixed: 'right',
      width: 240,
      cellRender: {
        attrs: {
          nameField: 'project_name',
          nameTitle: '报告任务',
          onClick: onActionClick,
        },
        name: 'CellOperation',
        options: [
          {
            code: 'view',
            text: '查看任务',
          },
          {
            code: 'cancel',
            danger: (row: ReportJobItem) => row.status === 'running',
            show: (row: ReportJobItem) =>
              ['pending', 'running'].includes(row.status),
            text: (row: ReportJobItem) =>
              row.status === 'running' ? '终止运行' : '取消任务',
          },
          {
            code: 'retry',
            show: (row: ReportJobItem) =>
              ['cancelled', 'failed'].includes(row.status),
            text: '重新生成',
          },
          {
            code: 'delete',
            show: (row: ReportJobItem) =>
              ['cancelled', 'completed', 'failed'].includes(row.status),
            text: '删除',
          },
        ],
      },
    },
  ];
}
