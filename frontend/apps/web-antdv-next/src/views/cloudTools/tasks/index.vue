<script lang="ts" setup>
/**
 * 任务中心 - 查看和管理所有分析任务
 */
import type { TaskStatusResponse } from '#/api/analysis-tools';

import { computed, nextTick, onActivated, onDeactivated, onMounted, onUnmounted, ref, watch } from 'vue';
import { useRoute, useRouter } from 'vue-router';

import { Page } from '@vben/common-ui';

import { Icon } from '@iconify/vue';
import {
  Badge,
  Button,
  Drawer,
  message,
  Modal,
  Popconfirm,
  Progress,
  Select,
  SelectOption,
  Space,
  Table,
  Tag,
  Tooltip,
} from 'antdv-next';

import {
  cancelTask,
  deleteTask,
  deleteTasksBatch,
  getTaskList,
  getTaskStatus,
  saveTaskFilesToMyData,
} from '#/api/analysis-tools';
import { fetchAuthenticatedText } from '#/api/request';
import { formatDateTime } from '#/shared';

const router = useRouter();
const route = useRoute();

// 状态
const loading = ref(false);
const tasks = ref<TaskStatusResponse[]>([]);
const total = ref(0);
const page = ref(1);
const pageSize = ref(20);
const statusFilter = ref<string | undefined>(undefined);
const selectedRowKeys = ref<number[]>([]);

// 自动刷新
let refreshTimer: ReturnType<typeof setInterval> | null = null;
let fetchTasksPromise: Promise<void> | null = null;

// 状态颜色映射
const statusConfig: Record<
  string,
  { color: string; icon: string; text: string }
> = {
  pending: { color: 'default', icon: 'lucide:clock-3', text: '等待中' },
  running: { color: 'processing', icon: 'lucide:loader-circle', text: '运行中' },
  completed: { color: 'success', icon: 'lucide:check-circle-2', text: '已完成' },
  failed: { color: 'error', icon: 'lucide:alert-circle', text: '失败' },
  cancelling: { color: 'warning', icon: 'lucide:loader-circle', text: '取消中' },
  cancelled: { color: 'warning', icon: 'lucide:ban', text: '已取消' },
};

// 表格列定义
const columns = [
  { title: '任务名称', dataIndex: 'task_name', key: 'task_name', ellipsis: true, width: 200 },
  { title: '工具', dataIndex: 'tool_name', key: 'tool_name', width: 150 },
  { title: '状态', dataIndex: 'status', key: 'status', width: 120 },
  { title: '进度', dataIndex: 'progress', key: 'progress', width: 150 },
  { title: '创建时间', dataIndex: 'created_at', key: 'created_at', width: 180 },
  { title: '完成时间', dataIndex: 'completed_at', key: 'completed_at', width: 180 },
  { title: '操作', key: 'action', width: 180, fixed: 'right' as const },
];

// 格式化时间（后端返回无时区后缀的 UTC 时间戳）
const formatTime = (time: null | string) =>
  formatDateTime(time, { assumeUtc: true });

// 加载任务列表
const fetchTasks = async () => {
  if (fetchTasksPromise) {
    return fetchTasksPromise;
  }

  let request!: Promise<void>;
  request = (async () => {
    loading.value = true;
    try {
      const res = await getTaskList({
        status: statusFilter.value,
        page: page.value,
        page_size: pageSize.value,
      });
      tasks.value = res.items;
      total.value = res.total;
    } catch (error) {
      console.error('获取任务列表失败:', error);
    } finally {
      loading.value = false;
      if (fetchTasksPromise === request) {
        fetchTasksPromise = null;
      }
    }
  })();

  fetchTasksPromise = request;
  return request;
};

const openTaskFromQuery = async () => {
  const rawTaskId = route.query.task_id;
  const taskId = Number(Array.isArray(rawTaskId) ? rawTaskId[0] : rawTaskId);
  if (!taskId || logModalVisible.value) return;

  let task = tasks.value.find((item) => item.id === taskId);
  if (!task) {
    try {
      task = await getTaskStatus(taskId);
    } catch {
      message.error('任务不存在或已被删除');
      return;
    }
  }
  viewTaskLog(task);
};

// 查看任务结果
const viewTask = (task: TaskStatusResponse) => {
  router.push({
    path: `/analysis/tool/${task.tool_id}`,
    query: { task_id: String(task.id), task_name: task.task_name || undefined },
  });
};

// 进入任务详情页
const goToTaskDetail = (task: TaskStatusResponse) => {
  router.push({ name: 'TaskDetail', params: { taskId: String(task.id) } });
};

// 删除单个任务
const handleDelete = async (task: TaskStatusResponse) => {
  try {
    await deleteTask(task.id);
    message.success('删除成功');
    fetchTasks();
  } catch {
    message.error('删除失败');
  }
};

// 取消任务
const handleCancel = async (task: TaskStatusResponse) => {
  try {
    const result = await cancelTask(task.id);
    message.success(result.status === 'cancelled' ? '任务已取消' : '取消请求已提交');
    fetchTasks();
  } catch (error: any) {
    message.error(error?.msg || error?.detail || '取消任务失败');
  }
};

// 保存结果文件到我的数据
const savingTaskId = ref<null | number>(null);
const handleSaveToMyData = async (task: TaskStatusResponse) => {
  savingTaskId.value = task.id;
  try {
    const res = await saveTaskFilesToMyData(task.id);
    message.success(`已保存到我的数据「${res.folder_name}」（${res.saved_count} 个文件）`);
  } catch (error: any) {
    message.error(error?.msg || error?.detail || '保存到我的数据失败');
  } finally {
    savingTaskId.value = null;
  }
};

// 批量删除
const handleBatchDelete = () => {
  if (selectedRowKeys.value.length === 0) {
    message.warning('请先选择要删除的任务');
    return;
  }
  Modal.confirm({
    title: '确认删除',
    content: `确定要删除选中的 ${selectedRowKeys.value.length} 个任务吗？`,
    okText: '删除',
    okType: 'danger',
    cancelText: '取消',
    async onOk() {
      try {
        await deleteTasksBatch(selectedRowKeys.value);
        message.success(`成功删除 ${selectedRowKeys.value.length} 个任务`);
        selectedRowKeys.value = [];
        fetchTasks();
      } catch {
        message.error('删除失败');
      }
    },
  });
};

// 表格选择
const rowSelection = computed(() => ({
  selectedRowKeys: selectedRowKeys.value,
  onChange: (keys: (number | string)[]) => {
    selectedRowKeys.value = keys.map(k => Number(k));
  },
}));

// 分页变化
const handleTableChange = (paginationInfo: any) => {
  page.value = paginationInfo.current || 1;
  pageSize.value = paginationInfo.pageSize || 20;
  fetchTasks();
};

// 状态筛选变化
const handleStatusChange = (value: any) => {
  statusFilter.value = value as string | undefined;
  page.value = 1;
  fetchTasks();
};

// 手动刷新
const handleRefresh = () => { fetchTasks(); };

// ========== 日志弹窗 ==========
const logModalVisible = ref(false);
const currentLogTask = ref<TaskStatusResponse | null>(null);
const logContent = ref('');
const logLoading = ref(false);
let logPollTimer: ReturnType<typeof setInterval> | null = null;
const logContainerRef = ref<HTMLElement | null>(null);
let fetchLogPromise: Promise<void> | null = null;
let fetchLogTaskId: null | number = null;

// 读取日志文件
const fetchLog = async (taskId: number) => {
  if (fetchLogPromise && fetchLogTaskId === taskId) {
    return fetchLogPromise;
  }

  fetchLogTaskId = taskId;
  let request!: Promise<void>;
  request = (async () => {
    try {
      const content = await fetchAuthenticatedText(
        `/api/v1/sys/analysis-tools/tasks/${taskId}/files/run.log`,
        { silentError: true },
      );
      if (currentLogTask.value?.id !== taskId) return;
      logContent.value = content;
      await nextTick();
      if (logContainerRef.value) {
        logContainerRef.value.scrollTop = logContainerRef.value.scrollHeight;
      }
    } catch (e: any) {
      if (currentLogTask.value?.id !== taskId) return;
      const status = e?.response?.status;
      if (status === 404) {
        logContent.value = '日志文件尚未生成，任务可能还在排队中...';
      } else if (status) {
        logContent.value = `读取日志失败 (HTTP ${status})`;
      } else {
        logContent.value = `读取日志出错: ${e?.message || e}`;
      }
    } finally {
      if (fetchLogPromise === request) {
        fetchLogPromise = null;
        fetchLogTaskId = null;
      }
    }
  })();

  fetchLogPromise = request;
  return request;
};

// 打开日志弹窗
const viewTaskLog = (task: TaskStatusResponse) => {
  stopLogPoll();
  currentLogTask.value = task;
  logContent.value = '';
  logLoading.value = true;
  logModalVisible.value = true;
  fetchLog(task.id).finally(() => { logLoading.value = false; });

  // running 状态下轮询
  if (['running', 'pending', 'cancelling'].includes(task.status)) {
    logPollTimer = setInterval(() => {
      fetchLog(task.id);
      fetchTasks().then(() => {
        const updated = tasks.value.find(t => t.id === task.id);
        if (updated) {
          currentLogTask.value = updated;
          if (!['running', 'pending', 'cancelling'].includes(updated.status)) {
            stopLogPoll();
          }
        }
      });
    }, 3000);
  }
};

const stopLogPoll = () => {
  if (logPollTimer) { clearInterval(logPollTimer); logPollTimer = null; }
};

// 弹窗关闭时停止轮询
watch(logModalVisible, (visible) => { if (!visible) stopLogPoll(); });

// 是否有运行中的任务
const hasRunningTasks = computed(() =>
  tasks.value.some((t) => ['running', 'pending', 'cancelling'].includes(t.status)),
);

const startAutoRefresh = () => {
  if (refreshTimer) return;
  refreshTimer = setInterval(() => {
    if (hasRunningTasks.value) fetchTasks();
  }, 10000);
};

const stopAutoRefresh = () => {
  if (refreshTimer) { clearInterval(refreshTimer); refreshTimer = null; }
};

const applyStatusFromQuery = () => {
  const rawStatus = Array.isArray(route.query.status)
    ? route.query.status[0]
    : route.query.status;
  if (typeof rawStatus === 'string' && rawStatus in statusConfig) {
    statusFilter.value = rawStatus;
    page.value = 1;
  } else if (route.query.status === undefined) {
    // Preserve user selection unless explicitly navigated with a status query.
  }
};

onMounted(async () => {
  applyStatusFromQuery();
  await fetchTasks();
  await openTaskFromQuery();
  startAutoRefresh();
});
onActivated(async () => {
  applyStatusFromQuery();
  await fetchTasks();
  await openTaskFromQuery();
  startAutoRefresh();
});
onDeactivated(() => { stopAutoRefresh(); stopLogPoll(); });
onUnmounted(() => { stopAutoRefresh(); stopLogPoll(); });
</script>

<template>
  <Page auto-content-height class="task-center">
    <div class="header">
      <h1 class="title">
        <Icon icon="lucide:clipboard-list" class="title-icon" />
        任务中心
      </h1>
      <Space>
        <Button v-if="selectedRowKeys.length > 0" danger @click="handleBatchDelete">
          <Icon icon="lucide:trash-2" />
          删除选中 ({{ selectedRowKeys.length }})
        </Button>
        <Select v-model:value="statusFilter" placeholder="筛选状态" allow-clear style="width: 140px" @change="handleStatusChange">
          <SelectOption value="pending">等待中</SelectOption>
          <SelectOption value="running">运行中</SelectOption>
          <SelectOption value="completed">已完成</SelectOption>
          <SelectOption value="failed">失败</SelectOption>
          <SelectOption value="cancelling">取消中</SelectOption>
          <SelectOption value="cancelled">已取消</SelectOption>
        </Select>
        <Button @click="handleRefresh">
          <Icon icon="lucide:rotate-cw" /> 刷新
        </Button>
      </Space>
    </div>

    <div class="content">
      <Table
        :columns="columns" :data-source="tasks" :loading="loading"
        :pagination="{ current: page, pageSize, total, showSizeChanger: true, showQuickJumper: true, showTotal: (t: number) => `共 ${t} 条` }"
        :row-selection="rowSelection" :scroll="{ x: 1100 }" row-key="id" size="middle" @change="handleTableChange"
      >
        <template #bodyCell="{ column, record }">
          <template v-if="column.key === 'task_name'">
            <a class="task-name-link" @click="goToTaskDetail(record as TaskStatusResponse)">
              {{ record.task_name || `任务 #${record.id}` }}
            </a>
          </template>
          <template v-else-if="column.key === 'tool_name'">
            <Tag color="blue">{{ record.tool_name || '未知工具' }}</Tag>
          </template>
          <template v-else-if="column.key === 'status'">
            <Badge :status="statusConfig[record.status]?.color as any" :text="statusConfig[record.status]?.text" />
          </template>
          <template v-else-if="column.key === 'progress'">
            <div class="tabular-nums">
              <Progress v-if="record.status === 'running'" :percent="record.progress" size="small" status="active" />
              <Progress v-else-if="record.status === 'completed'" :percent="100" size="small" status="success" />
              <Tag v-else-if="record.status === 'failed'" color="error">执行失败</Tag>
              <Tag v-else-if="record.status === 'cancelled'" color="warning">已取消</Tag>
              <span v-else class="text-muted-foreground">-</span>
            </div>
          </template>
          <template v-else-if="column.key === 'created_at'">
            <span class="tabular-nums">{{ formatTime(record.created_at) }}</span>
          </template>
          <template v-else-if="column.key === 'completed_at'">
            <span class="tabular-nums">{{ formatTime(record.completed_at) }}</span>
          </template>
          <template v-else-if="column.key === 'action'">
            <Space>
              <Tooltip title="在工具中查看结果">
                <Button type="link" size="small" :disabled="record.status !== 'completed'" @click.stop="viewTask(record as TaskStatusResponse)">
                  <Icon icon="lucide:eye" style="font-size: 16px" />
                </Button>
              </Tooltip>
              <Tooltip title="保存到我的数据">
                <Button
                  type="link"
                  size="small"
                  :disabled="record.status !== 'completed'"
                  :loading="savingTaskId === record.id"
                  @click.stop="handleSaveToMyData(record as TaskStatusResponse)"
                >
                  <Icon icon="lucide:save" style="font-size: 16px" />
                </Button>
              </Tooltip>
              <Popconfirm
                v-if="record.status === 'pending' || record.status === 'running'"
                title="确定要取消此任务吗？"
                ok-text="取消任务"
                cancel-text="继续运行"
                @confirm="handleCancel(record as TaskStatusResponse)"
              >
                <Tooltip title="取消任务">
                  <Button type="link" size="small" danger @click.stop>
                    <Icon icon="lucide:square" style="font-size: 16px" />
                  </Button>
                </Tooltip>
              </Popconfirm>
              <Tooltip title="查看日志">
                <Button type="link" size="small" @click.stop="viewTaskLog(record as TaskStatusResponse)">
                  <Icon icon="lucide:file-text" style="font-size: 16px" />
                </Button>
              </Tooltip>
              <Popconfirm title="确定要删除此任务吗？" ok-text="删除" cancel-text="取消" @confirm="handleDelete(record as TaskStatusResponse)">
                <Tooltip title="删除">
                  <Button type="link" size="small" danger @click.stop>
                    <Icon icon="lucide:trash-2" style="font-size: 16px" />
                  </Button>
                </Tooltip>
              </Popconfirm>
            </Space>
          </template>
        </template>
      </Table>
    </div>

    <!-- 日志抽屉 -->
    <Drawer
      v-model:open="logModalVisible"
      :title="`任务日志 - ${currentLogTask?.task_name || '任务 #' + currentLogTask?.id}`"
      placement="right" width="600" :body-style="{ padding: '16px', display: 'flex', flexDirection: 'column' }"
    >
      <div class="log-status-bar">
        <Badge v-if="currentLogTask" :status="statusConfig[currentLogTask.status]?.color as any" :text="statusConfig[currentLogTask.status]?.text" />
        <span v-if="currentLogTask?.status === 'running'" class="log-live-badge">
          <span class="live-dot" /> 实时日志
        </span>
      </div>

      <div ref="logContainerRef" class="log-terminal workbench-log-terminal">
        <div v-if="logLoading" class="log-loading">
          <Icon icon="lucide:loader-circle" class="loading-icon" />
          <span>正在加载日志...</span>
        </div>
        <pre v-else class="log-pre">{{ logContent || '暂无日志输出' }}</pre>
      </div>

      <div class="log-meta tabular-nums">
        <span><strong>创建：</strong>{{ formatTime(currentLogTask?.created_at ?? null) }}</span>
        <span v-if="currentLogTask?.started_at"><strong>开始：</strong>{{ formatTime(currentLogTask?.started_at) }}</span>
        <span v-if="currentLogTask?.completed_at"><strong>完成：</strong>{{ formatTime(currentLogTask?.completed_at) }}</span>
      </div>
    </Drawer>
  </Page>
</template>

<style scoped>
.task-center {
  padding: 20px;
  background-color: var(--workbench-bg-layout);
}

.header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 16px;
}

.title {
  display: flex;
  gap: 10px;
  align-items: center;
  margin: 0;
  font-size: 20px;
  font-weight: 600;
  color: var(--workbench-text);
}

.title-icon {
  font-size: 22px;
  color: hsl(var(--primary));
}

.content {
  padding: 16px 20px;
  background-color: var(--workbench-surface);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-card);
}

.task-name-link {
  display: inline-block;
  max-width: 200px;
  overflow: hidden;
  font-weight: 500;
  color: hsl(var(--primary));
  text-overflow: ellipsis;
  white-space: nowrap;
  cursor: pointer;
}

.task-name-link:hover {
  text-decoration: underline;
}

/* ========== 日志弹窗 ========== */
.log-status-bar {
  display: flex;
  gap: 12px;
  align-items: center;
  margin-bottom: 12px;
}

.log-live-badge {
  display: inline-flex;
  gap: 6px;
  align-items: center;
  padding: 2px 10px;
  font-size: 12px;
  font-weight: 500;
  color: hsl(var(--success));
  background-color: var(--workbench-success-soft);
  border: 1px solid var(--workbench-success-border);
  border-radius: 6px;
}

.live-dot {
  display: inline-block;
  width: 6px;
  height: 6px;
  background-color: hsl(var(--success));
  border-radius: 50%;
  animation: pulse 1.5s ease-in-out infinite;
}

@keyframes pulse {
  0%,
  100% {
    opacity: 1;
  }

  50% {
    opacity: 0.3;
  }
}

.log-terminal {
  flex: 1;
  min-height: 200px;
  overflow-y: auto;
}

.log-loading {
  display: flex;
  gap: 10px;
  align-items: center;
  justify-content: center;
  padding: 40px;
  color: var(--workbench-text-muted);
}

.loading-icon {
  font-size: 18px;
  color: var(--workbench-text-muted);
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from {
    transform: rotate(0deg);
  }

  to {
    transform: rotate(360deg);
  }
}

.log-pre {
  padding: 4px 2px;
  margin: 0;
  font-family: inherit;
  font-size: 12px;
  line-height: 1.65;
  color: inherit;
  word-break: break-word;
  white-space: pre-wrap;
}

.log-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 20px;
  padding: 12px 0 0;
  margin-top: 12px;
  font-size: 12px;
  color: var(--workbench-text-muted);
  border-top: 1px solid var(--workbench-border);
}
</style>
