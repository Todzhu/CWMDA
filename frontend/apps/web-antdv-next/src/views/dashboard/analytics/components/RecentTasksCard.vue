<script lang="ts" setup>
import type { TaskStatusResponse } from '#/api/analysis-tools';

import { IconifyIcon } from '@vben/icons';
import { Button, Empty, Progress, Skeleton, Tag } from 'antdv-next';

import { formatRelativeTime } from '#/shared';

defineProps<{
  loading: boolean;
  tasks: TaskStatusResponse[];
}>();

const emit = defineEmits<{
  (e: 'selectTask', task: TaskStatusResponse): void;
  (e: 'viewAll'): void;
}>();

interface TaskStatusAppearance {
  color: string;
  icon: string;
  label: string;
  progressStatus?: 'active' | 'exception' | 'normal' | 'success';
}

const STATUS_META: Record<string, TaskStatusAppearance> = {
  cancelled: { color: 'default', icon: 'lucide:ban', label: '已取消' },
  cancelling: { color: 'warning', icon: 'lucide:loader-circle', label: '取消中' },
  completed: {
    color: 'success',
    icon: 'lucide:check-circle-2',
    label: '已完成',
    progressStatus: 'success',
  },
  failed: {
    color: 'error',
    icon: 'lucide:x-circle',
    label: '失败',
    progressStatus: 'exception',
  },
  pending: { color: 'default', icon: 'lucide:clock-3', label: '等待中' },
  running: {
    color: 'processing',
    icon: 'lucide:loader-circle',
    label: '运行中',
    progressStatus: 'active',
  },
};

function getStatusMeta(status?: string): TaskStatusAppearance {
  const key = String(status || '').trim().toLowerCase();
  return (
    STATUS_META[key] ?? {
      color: 'default',
      icon: 'lucide:help-circle',
      label: status || '未知状态',
    }
  );
}

function getTaskProgress(task: TaskStatusResponse): number {
  if (task.status === 'completed') return 100;
  if (task.status === 'failed') return task.progress || 0;
  return Math.min(Math.max(task.progress || 0, 0), 99);
}

function getTaskTitle(task: TaskStatusResponse): string {
  return task.task_name || `${task.tool_name || '分析任务'} #${task.id}`;
}
</script>

<template>
  <section class="swiss-panel">
    <div class="panel-header">
      <div class="panel-title-wrap">
        <span class="panel-index font-mono-code">01</span>
        <div>
          <h2>最近任务</h2>
          <span>最新提交的分析任务队列</span>
        </div>
      </div>
      <Button size="small" @click="emit('viewAll')">
        全部任务
        <IconifyIcon icon="lucide:chevron-right" />
      </Button>
    </div>

    <div class="panel-body">
      <Skeleton v-if="loading" active />
      <Empty v-else-if="tasks.length === 0" description="暂无任务" />
      <div v-else class="task-list">
        <button
          v-for="task in tasks"
          :key="task.id"
          class="task-row"
          type="button"
          @click="emit('selectTask', task)"
        >
          <span class="task-main">
            <span class="task-title-line">
              <span class="task-name">{{ getTaskTitle(task) }}</span>
              <Tag :color="getStatusMeta(task.status).color">
                <template #icon>
                  <IconifyIcon :icon="getStatusMeta(task.status).icon" />
                </template>
                {{ getStatusMeta(task.status).label }}
              </Tag>
            </span>
            <span class="task-sub">
              <span>{{ task.tool_name || '未命名工具' }}</span>
              <span class="font-mono-code">{{
                formatRelativeTime(task.created_at, { assumeUtc: true })
              }}</span>
            </span>
          </span>
          <span class="task-progress">
            <Progress
              :percent="getTaskProgress(task)"
              :show-info="false"
              :status="getStatusMeta(task.status).progressStatus"
              size="small"
            />
            <span class="task-percent font-mono-code tabular-nums">
              {{ getTaskProgress(task) }}%
            </span>
          </span>
          <span class="task-action">
            {{ task.status === 'completed' ? '查看结果' : '查看详情' }}
          </span>
        </button>
      </div>
    </div>
  </section>
</template>

<style scoped>
.swiss-panel {
  overflow: hidden;
  background: var(--workbench-surface);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-card);
}

.panel-header {
  display: flex;
  gap: 12px;
  align-items: center;
  justify-content: space-between;
  padding: 11px 16px;
  background: var(--workbench-surface-subtle);
  border-bottom: 1px solid var(--workbench-border);
}

.panel-title-wrap {
  display: flex;
  gap: 10px;
  align-items: baseline;
}

.panel-index {
  font-size: 11px;
  font-weight: 700;
  color: var(--swiss-signal);
}

.panel-header h2 {
  display: inline;
  margin: 0 8px 0 0;
  font-size: 14px;
  font-weight: 700;
  line-height: 1.4;
  color: var(--workbench-text);
}

.panel-header span {
  font-size: 12px;
  color: var(--workbench-text-muted);
}

.panel-header :deep(.ant-btn) {
  display: inline-flex;
  gap: 4px;
  align-items: center;
}

.panel-body {
  padding: 0;
}

.panel-body:has(.ant-skeleton),
.panel-body:has(.ant-empty) {
  padding: 20px 16px;
}

.task-list {
  display: flex;
  flex-direction: column;
}

.task-row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 170px 76px;
  gap: 16px;
  align-items: center;
  width: 100%;
  padding: 13px 16px;
  text-align: left;
  cursor: pointer;
  background: var(--workbench-surface);
  border: 0;
  border-bottom: 1px solid var(--workbench-border-soft);
  transition: background-color 160ms var(--ease-workbench);
}

.task-row:last-child {
  border-bottom: 0;
}

.task-row:hover {
  background: var(--workbench-surface-hover);
}

.task-main {
  min-width: 0;
}

.task-title-line {
  display: flex;
  gap: 8px;
  align-items: center;
  min-width: 0;
}

.task-name {
  overflow: hidden;
  text-overflow: ellipsis;
  font-size: 13.5px;
  font-weight: 600;
  color: var(--workbench-text);
  white-space: nowrap;
}

.task-sub {
  display: flex;
  gap: 12px;
  margin-top: 4px;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  color: var(--workbench-text-muted);
}

.task-sub span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.task-progress {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 38px;
  gap: 8px;
  align-items: center;
  min-width: 0;
}

.task-percent {
  font-size: 12px;
  font-weight: 600;
  color: var(--workbench-text-secondary);
  text-align: right;
}

.task-action {
  font-size: 12.5px;
  font-weight: 600;
  color: var(--swiss-signal);
  text-align: right;
  white-space: nowrap;
}

@media (max-width: 920px) {
  .task-row {
    grid-template-columns: 1fr;
    gap: 10px;
  }

  .task-action {
    text-align: left;
  }
}
</style>
