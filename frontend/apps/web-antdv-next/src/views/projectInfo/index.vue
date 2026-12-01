<script lang="ts" setup>
import type {
  ProjectInfoItem,
  ProjectInfoQueryParams,
  ProjectInfoSyncStatus,
} from './types';

import { computed, onBeforeUnmount, onMounted, reactive, ref } from 'vue';

import { Page } from '@vben/common-ui';
import { useUserStore } from '@vben/stores';

import { Alert, Button, Card, message, Table, Tag } from 'antdv-next';

import {
  getProjectInfoSyncStatusApi,
  listProjectInfoApi,
  listProjectInfoSecondLevelCodesApi,
  syncProjectInfoApi,
} from '#/api/project-info';
import { formatDateTime } from '#/shared';

import ProjectInfoDetailDrawer from './components/ProjectInfoDetailDrawer.vue';
import ProjectInfoQueryCard from './components/ProjectInfoQueryCard.vue';

const userStore = useUserStore();

const loading = ref(false);
const syncing = ref(false);
const detailOpen = ref(false);
const currentRecord = ref<null | ProjectInfoItem>(null);
const syncStatus = ref<null | ProjectInfoSyncStatus>(null);
const secondLevelCodeOptions = ref<{ label: string; value: string }[]>([]);
const tableData = ref<ProjectInfoItem[]>([]);
const tableHostRef = ref<HTMLElement | null>(null);
const tableScrollY = ref<number>(420);
let resizeObserver: null | ResizeObserver = null;

const updateTableScrollY = () => {
  const host = tableHostRef.value;
  if (!host) return;
  // 预留表头 (40px) + 底部分页栏 (54px)，确保表格内容在卡片内完整滚动且分页栏稳稳沉底
  const nextHeight = Math.max(220, Math.floor(host.clientHeight - 94));
  tableScrollY.value = nextHeight;
};
const pagination = reactive({
  current: 1,
  pageSize: 20,
  showSizeChanger: true,
  showTotal: (total: number) => `共 ${total} 条`,
  total: 0,
});
const queryParams = ref<ProjectInfoQueryParams>({
  customer_company: '',
  keyword: '',
  project_name: '',
  project_no: '',
  second_level_code: undefined,
});

const canSync = computed(() =>
  Boolean(
    (userStore.userInfo as { is_superuser?: boolean } | null)?.is_superuser,
  ),
);

const columns: any[] = [
  { dataIndex: 'project_no', fixed: 'left', title: '项目编号', width: 140 },
  { dataIndex: 'project_name', fixed: 'left', title: '项目名称', width: 260 },
  { dataIndex: 'customer_company', title: '客户单位', width: 220 },
  { dataIndex: 'project_contact_name', title: '项目联系人', width: 130 },
  { dataIndex: 'project_manager_name', title: '项目经理', width: 120 },
  { dataIndex: 'saler_name', title: '销售', width: 110 },
  { dataIndex: 'contract_no', title: '合同编号', width: 150 },
  { dataIndex: 'single_cell_again_flag', title: '云平台分析', width: 120 },
  { dataIndex: 'operation', fixed: 'right', title: '操作', width: 96 },
];

const formatSingleCellAgainFlag = (value?: null | number) => {
  if (value === 1) return '允许';
  if (value === 0) return '不允许';
  return '';
};

const syncStatusText = computed(() => {
  const status = syncStatus.value;
  if (!status) {
    return '尚未同步';
  }
  const cachedTotal = status.cached_total ?? 0;
  if (!status.last_sync_finished_at) {
    return `本地缓存 ${cachedTotal} 条（尚未完成同步）`;
  }
  return `上次同步 ${formatDateTime(status.last_sync_finished_at)}，本地缓存 ${cachedTotal} 条`;
});

const syncStatusTagColor = computed(() => {
  const status = syncStatus.value?.last_sync_status;
  if (status === 'failed') return 'error';
  if (status === 'running') return 'processing';
  if (syncStatus.value?.last_sync_finished_at) return 'green';
  return 'default';
});

const syncErrorBanner = computed(() => {
  const status = syncStatus.value;
  if (!status) return '';
  if (status.last_sync_error) {
    return `最近一次 LIMS 同步异常：${status.last_sync_error}`;
  }
  if (status.last_sync_status === 'failed') {
    return '最近一次 LIMS 同步失败，当前展示本地缓存数据。';
  }
  return '';
});

const cleanedParams = () => {
  const params: ProjectInfoQueryParams = {
    page: pagination.current,
    size: pagination.pageSize,
  };
  for (const [key, value] of Object.entries(queryParams.value)) {
    const text = String(value || '').trim();
    if (text) {
      (params as Record<string, number | string>)[key] = text;
    }
  }
  return params;
};

const fetchData = async () => {
  loading.value = true;
  try {
    const data = await listProjectInfoApi(cleanedParams());
    tableData.value = data.items || [];
    pagination.total = data.total ?? 0;
    pagination.current = data.page ?? pagination.current;
    pagination.pageSize = data.size ?? pagination.pageSize;
  } catch (error: any) {
    message.error(error?.message || error?.msg || '项目信息查询失败');
  } finally {
    loading.value = false;
  }
};

const fetchSyncStatus = async () => {
  try {
    syncStatus.value = await getProjectInfoSyncStatusApi();
  } catch {
    syncStatus.value = null;
  }
};

const fetchSecondLevelCodes = async () => {
  try {
    const data = await listProjectInfoSecondLevelCodesApi();
    secondLevelCodeOptions.value = (data.items || []).map((item) => ({
      label: item,
      value: item,
    }));
  } catch {
    secondLevelCodeOptions.value = [];
  }
};

const handleSync = async () => {
  if (!canSync.value) return;
  syncing.value = true;
  message.loading({
    content: '正在同步 LIMS 项目信息...',
    key: 'project-info-sync',
  });
  try {
    const result = await syncProjectInfoApi();
    message.success({
      content: `同步完成：${result.synced}/${result.total} 条`,
      key: 'project-info-sync',
    });
    pagination.current = 1;
    await fetchSyncStatus();
    await fetchData();
  } catch (error: any) {
    message.error({
      content: error?.message || error?.msg || '项目信息同步失败',
      key: 'project-info-sync',
    });
    await fetchSyncStatus();
  } finally {
    syncing.value = false;
  }
};

const handleSearch = () => {
  pagination.current = 1;
  fetchData();
};

const handleReset = () => {
  queryParams.value = {
    customer_company: '',
    keyword: '',
    project_name: '',
    project_no: '',
    second_level_code: undefined,
  };
  pagination.current = 1;
  fetchData();
};

const handleTableChange = (nextPagination: any) => {
  pagination.current = nextPagination.current || 1;
  pagination.pageSize = nextPagination.pageSize || 20;
  fetchData();
};

const openDetail = (record: any) => {
  currentRecord.value = record;
  detailOpen.value = true;
};

onMounted(() => {
  fetchSyncStatus();
  fetchSecondLevelCodes();
  fetchData();
  updateTableScrollY();
  if (typeof ResizeObserver !== 'undefined' && tableHostRef.value) {
    resizeObserver = new ResizeObserver(() => {
      updateTableScrollY();
    });
    resizeObserver.observe(tableHostRef.value);
  }
});

onBeforeUnmount(() => {
  resizeObserver?.disconnect();
  resizeObserver = null;
});
</script>

<template>
  <Page auto-content-height class="project-info-page">
    <div class="project-info-layout">
      <Alert
        v-if="syncErrorBanner"
        :message="syncErrorBanner"
        banner
        show-icon
        type="warning"
      />

      <ProjectInfoQueryCard
        v-model="queryParams"
        :second-level-code-options="secondLevelCodeOptions"
        @reset="handleReset"
        @search="handleSearch"
      />

      <Card class="table-card" :bordered="false">
        <template #title>
          <div class="table-title">
            <span>项目信息</span>
            <Tag class="font-mono-code">{{ pagination.total }} 条</Tag>
            <Tag :color="syncStatusTagColor">{{ syncStatusText }}</Tag>
          </div>
        </template>
        <template v-if="canSync" #extra>
          <Button :loading="syncing" @click="handleSync">同步数据</Button>
        </template>
        <div ref="tableHostRef" class="table-host">
          <Table
            :columns="columns"
            :data-source="tableData"
            :loading="loading"
            :pagination="pagination"
            :scroll="{ x: 1260, y: tableScrollY }"
            row-key="id"
            size="small"
            @change="handleTableChange"
          >
          <template #bodyCell="{ column, record, text }">
            <template v-if="column.dataIndex === 'project_no'">
              <Button
                class="project-link"
                type="link"
                @click="openDetail(record)"
              >
                {{ text || '-' }}
              </Button>
            </template>
            <template v-else-if="column.dataIndex === 'operation'">
              <Button size="small" type="link" @click="openDetail(record)">
                详情
              </Button>
            </template>
            <template v-else-if="column.dataIndex === 'single_cell_again_flag'">
              <Tag
                :color="
                  record.single_cell_again_flag === 1
                    ? 'green'
                    : record.single_cell_again_flag === 0
                      ? 'red'
                      : 'default'
                "
              >
                {{
                  formatSingleCellAgainFlag(record.single_cell_again_flag) ||
                  '-'
                }}
              </Tag>
            </template>
            <template v-else>
              <span>{{ text || '-' }}</span>
            </template>
          </template>
        </Table>
        </div>
      </Card>
    </div>

    <ProjectInfoDetailDrawer v-model:open="detailOpen" :record="currentRecord" />
  </Page>
</template>

<style scoped>
.project-info-page {
  height: 100%;
  background: var(--workbench-bg-layout);
}

.project-info-layout {
  display: flex;
  flex-direction: column;
  gap: 12px;
  height: 100%;
  min-height: 0;
  padding: 16px;
}

.table-card {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-card);
}

.table-card :deep(.ant-card-head) {
  flex: none;
}

.table-card :deep(.ant-card-body) {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
  padding: 0;
  overflow: hidden;
}

.table-host {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
}

.table-host :deep(.ant-table-wrapper),
.table-host :deep(.ant-spin-nested-loading),
.table-host :deep(.ant-spin-container) {
  display: flex;
  flex: 1;
  flex-direction: column;
  height: 100%;
  min-height: 0;
}

.table-host :deep(.ant-table) {
  flex: 1;
  min-height: 0;
  overflow: hidden;
}

.table-host :deep(.ant-table-pagination.ant-pagination) {
  flex: none;
  margin-top: auto !important;
}

.table-title {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}

.project-link {
  height: auto;
  padding: 0;
  white-space: normal;
}

@media (max-width: 768px) {
  .project-info-layout {
    padding: 10px;
  }
}
</style>
