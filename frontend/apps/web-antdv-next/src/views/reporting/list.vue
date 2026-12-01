<script lang="ts" setup>
import type { VbenFormProps } from '@vben/common-ui';

import type {
  OnActionClickParams,
  VxeTableGridOptions,
} from '#/adapter/vxe-table';
import type { ReportJobItem } from '#/api/reporting';

import { Page, VbenButton } from '@vben/common-ui';
import { MaterialSymbolsAdd } from '@vben/icons';

import { message, Modal } from 'antdv-next';

import { useVbenVxeGrid } from '#/adapter/vxe-table';
import {
  cancelReportJobApi,
  deleteReportJobApi,
  listReportJobsApi,
  retryReportJobApi,
} from '#/api/reporting';
import { router } from '#/router';

import { querySchema, useColumns } from './data';

const formOptions: VbenFormProps = {
  collapsed: true,
  showCollapseButton: true,
  submitButtonOptions: {
    content: '查询',
  },
  schema: querySchema,
};

function onActionClick({ code, row }: OnActionClickParams<ReportJobItem>) {
  switch (code) {
    case 'cancel': {
      confirmCancelReportJob(row);
      break;
    }
    case 'delete': {
      confirmDeleteReportJob(row);
      break;
    }
    case 'retry': {
      retryReportJob(row.id);
      break;
    }
    case 'view': {
      router.push(`/mock-report/${row.id}/view`);
      break;
    }
  }
}

const gridOptions: VxeTableGridOptions<ReportJobItem> = {
  rowConfig: {
    keyField: 'id',
  },
  height: 'auto',
  exportConfig: {},
  printConfig: {},
  toolbarConfig: {
    custom: true,
    export: true,
    print: true,
    refresh: true,
    refreshOptions: {
      code: 'query',
    },
    zoom: true,
  },
  columns: useColumns(onActionClick),
  proxyConfig: {
    ajax: {
      query: async ({ page }, formValues) => {
        return await listReportJobsApi({
          page: page.currentPage,
          page_size: page.pageSize,
          ...formValues,
        });
      },
    },
  },
};

const [Grid, gridApi] = useVbenVxeGrid({
  formOptions,
  gridOptions,
});

function onRefresh() {
  gridApi.query();
}

function errorMessage(error: any, fallback: string) {
  return error?.message || error?.msg || fallback;
}

function confirmCancelReportJob(row: ReportJobItem) {
  const isRunning = row.status === 'running';
  Modal.confirm({
    title: isRunning ? '终止正在运行的任务？' : '取消等待中的任务？',
    content: isRunning
      ? '系统将安全停止当前分析进程。单细胞任务已完成样本的质控结果会保留，稍后可重新生成。'
      : '取消后该任务不会开始执行，之后可以重新生成或删除。',
    okText: isRunning ? '确认终止' : '确认取消',
    cancelText: '返回',
    okButtonProps: { danger: isRunning },
    async onOk() {
      try {
        await cancelReportJobApi(row.id);
        message.success(isRunning ? '已提交终止请求' : '任务已取消');
        onRefresh();
      } catch (error) {
        message.error(errorMessage(error, '取消任务失败'));
        throw error;
      }
    },
  });
}

function confirmDeleteReportJob(row: ReportJobItem) {
  Modal.confirm({
    title: '删除报告任务？',
    content: `将永久删除“${row.project_name || row.project_id}”的任务记录和报告文件，此操作无法撤销。`,
    okText: '确认删除',
    cancelText: '取消',
    okButtonProps: { danger: true },
    async onOk() {
      try {
        await deleteReportJobApi(row.id);
        message.success('删除成功');
        onRefresh();
      } catch (error) {
        message.error(errorMessage(error, '删除任务失败'));
        throw error;
      }
    },
  });
}

async function retryReportJob(id: number) {
  try {
    await retryReportJobApi(id);
    message.success('已重新提交报告任务');
    onRefresh();
  } catch (error) {
    message.error(errorMessage(error, '重新提交任务失败'));
  }
}

function createReport() {
  router.push('/mock-report/create');
}
</script>

<template>
  <Page auto-content-height>
    <Grid>
      <template #toolbar-actions>
        <VbenButton @click="createReport">
          <MaterialSymbolsAdd class="size-5" />
          创建报告
        </VbenButton>
      </template>
    </Grid>
  </Page>
</template>
