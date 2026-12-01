import type { VbenFormSchema } from '#/adapter/form';
import type { OnActionClickFn, VxeGridProps } from '#/adapter/vxe-table';
import type { OnlineMonitorResult } from '#/api';

import { $t } from '@vben/locales';

import { DictEnum, getDictOptions } from '#/utils/dict';

export const querySchema: VbenFormSchema[] = [
  {
    component: 'Input',
    componentProps: {
      allowClear: true,
      placeholder: '搜索用户名、昵称或 IP 地址',
    },
    fieldName: 'username',
    label: '关键词',
  },
  {
    component: 'Select',
    componentProps: {
      allowClear: true,
      options: [
        { label: '在线', value: 1 },
        { label: '离线', value: 0 },
      ],
      placeholder: '全部状态',
    },
    fieldName: 'status',
    label: '会话状态',
  },
];

export function useColumns(
  onActionClick?: OnActionClickFn<OnlineMonitorResult>,
): VxeGridProps['columns'] {
  return [
    {
      field: 'seq',
      title: $t('common.table.id'),
      type: 'seq',
      width: 55,
    },
    { field: 'username', title: '用户名', minWidth: 120 },
    { field: 'nickname', title: '昵称', minWidth: 120 },
    {
      field: 'status',
      title: '状态',
      width: 95,
      cellRender: {
        name: 'CellTag',
        options: getDictOptions(DictEnum.USER_ONLINE_STATUS),
      },
    },
    { field: 'ip', title: 'IP 地址', minWidth: 135 },
    { field: 'os', title: '操作系统', minWidth: 120 },
    { field: 'browser', title: '浏览器', minWidth: 130 },
    { field: 'device', title: '设备', minWidth: 100 },
    { field: 'last_login_time', title: '最后登录时间', minWidth: 170 },
    { field: 'expire_time', title: '凭证过期时间', minWidth: 170 },
    {
      field: 'session_uuid',
      title: '会话 UUID',
      width: 160,
      showOverflow: 'tooltip',
    },
    {
      field: 'operation',
      title: $t('common.table.operation'),
      align: 'center',
      fixed: 'right',
      width: 120,
      cellRender: {
        attrs: {
          nameField: 'nickname',
          onClick: onActionClick,
        },
        name: 'CellOperation',
        options: [
          {
            code: 'delete',
            text: '强制下线',
          },
        ],
      },
    },
  ];
}
