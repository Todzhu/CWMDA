<script lang="ts" setup>
import type { VbenFormProps } from '@vben/common-ui';

import type {
  OnActionClickParams,
  VxeTableGridOptions,
} from '#/adapter/vxe-table';
import type { OnlineMonitorResult } from '#/api';

import { ref } from 'vue';

import { Page } from '@vben/common-ui';
import { $t } from '@vben/locales';

import { message, Tag } from 'antdv-next';

import { useVbenVxeGrid } from '#/adapter/vxe-table';
import { getOnlineMonitorApi, kickOutOnlineApi } from '#/api';

import { querySchema, useColumns } from './data';

const onlineUserCount = ref<number>(0);
const onlineSessionCount = ref<number>(0);
const totalSessionCount = ref<number>(0);

const formOptions: VbenFormProps = {
  collapsed: false,
  showCollapseButton: false,
  submitButtonOptions: {
    content: $t('common.form.query'),
  },
  schema: querySchema,
};

const gridOptions: VxeTableGridOptions<OnlineMonitorResult> = {
  rowConfig: {
    keyField: 'session_uuid',
  },
  virtualYConfig: {
    enabled: true,
    gt: 0,
  },
  height: 'auto',
  exportConfig: {},
  printConfig: {},
  toolbarConfig: {
    export: true,
    print: true,
    refresh: true,
    refreshOptions: {
      code: 'query',
    },
    custom: true,
    zoom: true,
  },
  pagerConfig: {
    enabled: false,
  },
  columns: useColumns(onActionClick),
  proxyConfig: {
    ajax: {
      query: async (_, formValues) => {
        const res = await getOnlineMonitorApi({});
        const onlineItems = res.filter((item) => item.status === 1);
        onlineSessionCount.value = onlineItems.length;
        onlineUserCount.value = new Set(
          onlineItems.map((item) => item.username),
        ).size;
        totalSessionCount.value = res.length;

        const keyword = String(formValues?.username || '')
          .trim()
          .toLowerCase();
        const statusFilter = formValues?.status;

        return res
          .filter((item) => {
            if (
              statusFilter !== undefined &&
              statusFilter !== null &&
              statusFilter !== '' &&
              item.status !== Number(statusFilter)
            ) {
              return false;
            }
            if (!keyword) return true;
            return (
              String(item.username || '')
                .toLowerCase()
                .includes(keyword) ||
              String(item.nickname || '')
                .toLowerCase()
                .includes(keyword) ||
              String(item.ip || '')
                .toLowerCase()
                .includes(keyword)
            );
          })
          .sort((a, b) => {
            if (b.status !== a.status) return b.status - a.status;
            return String(b.last_login_time || '').localeCompare(
              String(a.last_login_time || ''),
            );
          });
      },
    },
  },
};

const [Grid, gridApi] = useVbenVxeGrid({ formOptions, gridOptions });

function onRefresh() {
  gridApi.query();
}

function onActionClick({
  code,
  row,
}: OnActionClickParams<OnlineMonitorResult>) {
  if (code === 'delete') {
    kickOutOnlineApi(row.id, { session_uuid: row.session_uuid }).then(() => {
      message.success({
        content: $t('ui.actionMessage.deleteSuccess', [
          row.nickname || row.username,
        ]),
        key: 'action_process_msg',
      });
      onRefresh();
    });
  }
}
</script>

<template>
  <Page auto-content-height>
    <Grid>
      <template #toolbar-actions>
        <div class="online-summary-bar">
          <Tag color="success">
            <span>独立在线用户：<strong>{{ onlineUserCount }}</strong></span>
          </Tag>
          <Tag color="processing">
            <span>在线会话：<strong>{{ onlineSessionCount }}</strong></span>
          </Tag>
          <Tag color="default">
            <span>有效凭证总数：<strong>{{ totalSessionCount }}</strong></span>
          </Tag>
        </div>
      </template>
    </Grid>
  </Page>
</template>

<style scoped>
.online-summary-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  padding-left: 4px;
}

.online-summary-bar :deep(.ant-tag) {
  padding: 3px 10px;
  margin-inline-end: 0;
  border-radius: 6px;
  font-size: 13px;
}
</style>
