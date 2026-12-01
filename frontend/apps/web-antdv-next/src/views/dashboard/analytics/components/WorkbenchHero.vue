<script lang="ts" setup>
import { computed } from 'vue';

import { IconifyIcon } from '@vben/icons';
import { Avatar, Button } from 'antdv-next';

import { formatDateTime } from '#/shared';

export interface WorkbenchStatItem {
  color: string;
  icon: string;
  statusFilter?: string;
  title: string;
  value: number;
}

const props = defineProps<{
  avatarSrc: string;
  completedCount?: number;
  displayName: string;
  failedCount?: number;
  lastLoginTime?: null | string;
  runningCount?: number;
  statItems: WorkbenchStatItem[];
  totalCount?: number;
}>();

const emit = defineEmits<{
  (e: 'navigate', path: string): void;
  (e: 'openTasks', status?: string): void;
  (e: 'openTools'): void;
}>();

const resolvedTotal = computed(
  () => props.totalCount ?? props.statItems[0]?.value ?? 0,
);
const resolvedRunning = computed(
  () => props.runningCount ?? props.statItems[1]?.value ?? 0,
);
const resolvedCompleted = computed(
  () => props.completedCount ?? props.statItems[2]?.value ?? 0,
);
const resolvedFailed = computed(
  () => props.failedCount ?? props.statItems[3]?.value ?? 0,
);

const successRateText = computed(() => {
  const finished = resolvedCompleted.value + resolvedFailed.value;
  if (finished <= 0) {
    return resolvedTotal.value > 0 ? '执行中' : '暂无记录';
  }
  const rate = (resolvedCompleted.value / finished) * 100;
  return `成功率 ${rate.toFixed(rate % 1 === 0 ? 0 : 1)}%`;
});

const completedPct = computed(() =>
  resolvedTotal.value > 0
    ? (resolvedCompleted.value / resolvedTotal.value) * 100
    : 0,
);
const runningPct = computed(() =>
  resolvedTotal.value > 0
    ? (resolvedRunning.value / resolvedTotal.value) * 100
    : 0,
);
const failedPct = computed(() =>
  resolvedTotal.value > 0
    ? (resolvedFailed.value / resolvedTotal.value) * 100
    : 0,
);

function statValueColor(item: WorkbenchStatItem): string {
  if (item.value === 0 && item.statusFilter) {
    return '#a1a19a';
  }
  return item.color;
}

function statIconColor(item: WorkbenchStatItem): string {
  if (item.value === 0 && item.statusFilter) {
    return '#a1a19a';
  }
  return item.color;
}
</script>

<template>
  <section class="swiss-hero-strip">
    <div class="hero-identity-cell">
      <div class="welcome-user">
        <Avatar
          :size="42"
          shape="square"
          :src="avatarSrc"
          class="swiss-avatar"
        />
        <div class="welcome-copy">
          <div class="welcome-title-row">
            <h1>欢迎回来，{{ displayName }}</h1>
            <span class="welcome-kicker">当前工作区</span>
          </div>
          <p>
            上次登录：{{
              formatDateTime(lastLoginTime, { fallback: '暂无记录' })
            }}
          </p>
        </div>
      </div>

      <div class="welcome-actions">
        <Button type="primary" size="middle" @click="emit('navigate', '/my-data')">
          <template #icon>
            <IconifyIcon icon="lucide:cloud-upload" />
          </template>
          上传数据
        </Button>
        <Button size="middle" @click="emit('openTools')">
          <template #icon>
            <IconifyIcon icon="lucide:wrench" />
          </template>
          开始分析
        </Button>
        <Button size="middle" @click="emit('openTasks')">
          <template #icon>
            <IconifyIcon icon="lucide:list-todo" />
          </template>
          任务中心
        </Button>
      </div>
    </div>

    <div class="hero-metrics-panel">
      <div class="hero-stats-row">
        <button
          v-for="item in statItems"
          :key="item.title"
          type="button"
          class="hero-stat-cell"
          :title="`查看${item.title}`"
          @click="emit('openTasks', item.statusFilter)"
        >
          <div class="stat-head">
            <span class="stat-title">{{ item.title }}</span>
            <span
              class="stat-icon"
              :style="{ color: statIconColor(item) }"
            >
              <IconifyIcon :icon="item.icon" />
            </span>
          </div>
          <span
            class="stat-value font-mono-code tabular-nums"
            :style="{ color: statValueColor(item) }"
          >
            {{ item.value }}
          </span>
        </button>
      </div>

      <div class="hero-health-bar" aria-label="任务健康度分布">
        <div class="health-track">
          <span
            v-if="completedPct > 0"
            class="health-seg health-seg--completed"
            :style="{ width: `${completedPct}%` }"
          ></span>
          <span
            v-if="runningPct > 0"
            class="health-seg health-seg--running"
            :style="{ width: `${runningPct}%` }"
          ></span>
          <span
            v-if="failedPct > 0"
            class="health-seg health-seg--failed"
            :style="{ width: `${failedPct}%` }"
          ></span>
        </div>
        <span class="health-label font-mono-code tabular-nums">
          {{ successRateText }}
        </span>
      </div>
    </div>
  </section>
</template>

<style scoped>
.swiss-hero-strip {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 400px;
  overflow: hidden;
  background: var(--workbench-surface, #ffffff);
  border: 1px solid var(--workbench-border-strong, #c8c8c2);
  border-radius: var(--radius-card, 2px);
}

.hero-identity-cell {
  display: flex;
  flex-wrap: wrap;
  gap: 14px 20px;
  align-items: center;
  justify-content: space-between;
  min-width: 0;
  padding: 14px 20px;
  border-right: 1px solid var(--workbench-border, #c8c8c2);
}

.welcome-user {
  display: flex;
  gap: 12px;
  align-items: center;
  min-width: 0;
}

.swiss-avatar {
  flex: none;
  border: 1px solid var(--workbench-border-strong, #c8c8c2);
  border-radius: var(--radius-control, 2px);
}

.welcome-copy {
  min-width: 0;
}

.welcome-title-row {
  display: flex;
  gap: 8px;
  align-items: center;
  min-width: 0;
}

.welcome-copy h1 {
  margin: 0;
  overflow: hidden;
  font-size: 18px;
  font-weight: 700;
  line-height: 1.25;
  color: var(--workbench-text, #121212);
  text-overflow: ellipsis;
  letter-spacing: -0.02em;
  white-space: nowrap;
}

.welcome-kicker {
  flex: none;
  padding: 1px 6px;
  font-size: 10.5px;
  font-weight: 600;
  line-height: 16px;
  color: var(--swiss-signal, #ea580c);
  background: #fff7f2;
  border: 1px solid #fed7aa;
  border-radius: 2px;
}

.welcome-copy p {
  margin: 4px 0 0;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  color: var(--workbench-text-muted, #787872);
}

.welcome-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}

.welcome-actions :deep(.ant-btn) {
  display: inline-flex;
  gap: 6px;
  align-items: center;
  height: 32px;
  border-radius: 2px;
}

.hero-metrics-panel {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.hero-stats-row {
  display: grid;
  flex: 1;
  grid-template-columns: repeat(4, minmax(0, 1fr));
}

.hero-stat-cell {
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  min-width: 0;
  padding: 10px 12px;
  text-align: left;
  cursor: pointer;
  background: transparent;
  border: 0;
  border-right: 1px solid #e5e5df;
  transition: background-color 140ms ease;
}

.hero-stat-cell:last-child {
  border-right: 0;
}

.hero-stat-cell:hover {
  background: #f7f7f5;
}

.stat-head {
  display: flex;
  gap: 4px;
  align-items: center;
  justify-content: space-between;
}

.stat-title {
  overflow: hidden;
  font-size: 11.5px;
  font-weight: 600;
  color: var(--workbench-text-muted, #787872);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.stat-icon {
  display: inline-flex;
  flex: none;
  align-items: center;
  justify-content: center;
  font-size: 13px;
}

.stat-value {
  margin-top: 4px;
  font-size: 22px;
  font-weight: 700;
  line-height: 1.15;
  letter-spacing: -0.03em;
}

.hero-health-bar {
  display: flex;
  gap: 10px;
  align-items: center;
  height: 26px;
  padding: 0 14px;
  background: #f7f7f5;
  border-top: 1px solid #e5e5df;
}

.health-track {
  display: flex;
  flex: 1;
  height: 4px;
  overflow: hidden;
  background: #dfdfd9;
  border-radius: 1px;
}

.health-seg {
  height: 100%;
  transition: width 240ms ease;
}

.health-seg--completed {
  background: #15803d;
}

.health-seg--running {
  background: #ea580c;
}

.health-seg--failed {
  background: #dc2626;
}

.health-label {
  flex: none;
  font-size: 11px;
  font-weight: 600;
  color: #52524e;
}

@media (max-width: 1280px) {
  .swiss-hero-strip {
    grid-template-columns: 1fr;
  }

  .hero-identity-cell {
    border-right: 0;
    border-bottom: 1px solid var(--workbench-border, #c8c8c2);
  }
}

@media (max-width: 640px) {
  .hero-stats-row {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .hero-stat-cell {
    border-bottom: 1px solid #e5e5df;
  }
}
</style>
