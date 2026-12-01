<script lang="ts" setup>
import type { StorageUsage } from '#/api/my-data';
import type { PlatformStatusSummary } from '#/api/platform';

import { computed } from 'vue';

import { IconifyIcon } from '@vben/icons';
import { Button, Skeleton, Tag, Tooltip } from 'antdv-next';

import { formatFileSize } from '#/shared';

export interface QuickNavItem {
  color: string;
  icon: string;
  path: string;
  title: string;
}

const props = defineProps<{
  loadingPlatform: boolean;
  loadingStorage: boolean;
  platformStatus: null | PlatformStatusSummary;
  quickNavItems: QuickNavItem[];
  storageUsage: null | StorageUsage;
}>();

const emit = defineEmits<{
  (e: 'navigate', path: string): void;
}>();

const SEGMENT_COUNT = 12;

const LEVEL_META = {
  busy: { color: 'orange', label: '繁忙' },
  high: { color: 'error', label: '高负载' },
  normal: { color: 'success', label: '正常' },
};

const platformLevelMeta = computed(() => {
  const level = props.platformStatus?.level || 'normal';
  return LEVEL_META[level] ?? LEVEL_META.normal;
});

function getSegmentClasses(percent: number, dangerThreshold = 85): string[] {
  const safePercent = Math.min(Math.max(Number(percent) || 0, 0), 100);
  const filledCount = Math.round((safePercent / 100) * SEGMENT_COUNT);
  const isHigh = safePercent >= dangerThreshold;
  return Array.from({ length: SEGMENT_COUNT }, (_, idx) => {
    if (idx >= filledCount) return '';
    if (idx === filledCount - 1) return isHigh ? 'is-danger' : 'is-head';
    return 'is-filled';
  });
}

const cpuSegments = computed(() =>
  getSegmentClasses(props.platformStatus?.cpu_percent ?? 0),
);
const memorySegments = computed(() =>
  getSegmentClasses(props.platformStatus?.memory_percent ?? 0),
);
const storageSegments = computed(() =>
  getSegmentClasses(props.storageUsage?.percent ?? 0, 90),
);
</script>

<template>
  <aside class="side-column">
    <section class="swiss-panel">
      <div class="panel-header">
        <div class="panel-title-wrap">
          <span class="panel-index font-mono-code">03</span>
          <h2>快捷入口</h2>
        </div>
      </div>
      <div class="panel-body">
        <div class="quick-grid">
          <button
            v-for="item in quickNavItems"
            :key="item.title"
            class="quick-item"
            type="button"
            @click="emit('navigate', item.path)"
          >
            <span class="quick-icon">
              <IconifyIcon :icon="item.icon" />
            </span>
            <em>{{ item.title }}</em>
          </button>
        </div>
      </div>
    </section>

    <section class="swiss-panel strong">
      <div class="panel-header">
        <div class="panel-title-wrap">
          <span class="panel-index font-mono-code">遥测</span>
          <h2>平台运行状态</h2>
        </div>
        <Tag :color="platformLevelMeta.color">{{ platformLevelMeta.label }}</Tag>
      </div>

      <div class="panel-body">
        <Skeleton v-if="loadingPlatform" active :paragraph="{ rows: 2 }" />
        <div v-else class="platform-status">
          <p>{{ platformStatus?.message || '平台计算节点运行平稳' }}</p>

          <div class="meter-block">
            <div class="meter-head">
              <span>处理器占用</span>
              <strong class="font-mono-code tabular-nums">
                {{ Math.round(platformStatus?.cpu_percent || 0) }}%
              </strong>
            </div>
            <div class="swiss-seg-meter" aria-hidden="true">
              <span
                v-for="(cls, idx) in cpuSegments"
                :key="`cpu-${idx}`"
                :class="cls"
              ></span>
            </div>
          </div>

          <div class="meter-block">
            <div class="meter-head">
              <span>内存节点占用</span>
              <strong class="font-mono-code tabular-nums">
                {{ Math.round(platformStatus?.memory_percent || 0) }}%
              </strong>
            </div>
            <div class="swiss-seg-meter" aria-hidden="true">
              <span
                v-for="(cls, idx) in memorySegments"
                :key="`mem-${idx}`"
                :class="cls"
              ></span>
            </div>
          </div>

          <div class="platform-counts">
            <span>
              运行中
              <strong class="font-mono-code tabular-nums">
                {{ platformStatus?.running_tasks || 0 }}
              </strong>
            </span>
            <span>
              等待中
              <strong class="font-mono-code tabular-nums">
                {{ platformStatus?.pending_tasks || 0 }}
              </strong>
            </span>
          </div>
        </div>
      </div>
    </section>

    <section class="swiss-panel">
      <div class="panel-header">
        <div class="panel-title-wrap">
          <span class="panel-index font-mono-code">存储</span>
          <h2>我的数据</h2>
        </div>
        <Button size="small" @click="emit('navigate', '/my-data')">管理</Button>
      </div>

      <div class="panel-body">
        <Skeleton v-if="loadingStorage" active :paragraph="{ rows: 2 }" />
        <div v-else class="storage-status">
          <div class="storage-top">
            <span class="font-mono-code">{{
              formatFileSize(storageUsage?.used ?? 0)
            }}</span>
            <em class="font-mono-code">
              / {{ formatFileSize(storageUsage?.quota ?? 0) }}
            </em>
          </div>
          <div class="swiss-seg-meter" aria-hidden="true">
            <span
              v-for="(cls, idx) in storageSegments"
              :key="`sto-${idx}`"
              :class="cls"
            ></span>
          </div>
          <div class="storage-foot">
            <span class="font-mono-code">
              已用 {{ storageUsage?.percent || 0 }}%
            </span>
            <Tooltip title="进入我的数据查看或上传文件">
              <IconifyIcon icon="lucide:info" />
            </Tooltip>
          </div>
        </div>
      </div>
    </section>
  </aside>
</template>

<style scoped>
.side-column {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
}

.swiss-panel {
  overflow: hidden;
  background: var(--workbench-surface);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-card);
}

.swiss-panel.strong {
  border-color: var(--workbench-border-strong);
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
  gap: 8px;
  align-items: baseline;
}

.panel-index {
  font-size: 11px;
  font-weight: 700;
  color: var(--swiss-signal);
}

.panel-header h2 {
  margin: 0;
  font-size: 14px;
  font-weight: 700;
  line-height: 1.4;
  color: var(--workbench-text);
}

.panel-body {
  padding: 16px;
}

.quick-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}

.quick-item {
  display: flex;
  gap: 10px;
  align-items: center;
  min-width: 0;
  padding: 10px 12px;
  color: var(--workbench-text);
  text-align: left;
  cursor: pointer;
  background: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-card);
  transition:
    border-color 160ms var(--ease-workbench),
    background-color 160ms var(--ease-workbench),
    box-shadow 160ms var(--ease-workbench);
}

.quick-item:hover {
  background: var(--workbench-surface);
  border-color: var(--workbench-border-strong);
  box-shadow: inset 3px 0 0 var(--swiss-signal);
}

.quick-icon {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  font-size: 15px;
  color: var(--workbench-text);
  background: var(--workbench-surface);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

.quick-item:hover .quick-icon {
  color: var(--swiss-signal);
}

.quick-item em {
  overflow: hidden;
  text-overflow: ellipsis;
  font-size: 13px;
  font-style: normal;
  font-weight: 600;
  white-space: nowrap;
}

.platform-status,
.storage-status {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.platform-status p {
  margin: 0;
  font-size: 12.5px;
  line-height: 1.5;
  color: var(--workbench-text-secondary);
}

.meter-block {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.meter-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12px;
  color: var(--workbench-text-muted);
}

.meter-head strong {
  font-size: 12.5px;
  color: var(--workbench-text);
}

.platform-counts {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 8px;
  padding-top: 4px;
}

.platform-counts span {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 10px;
  font-size: 12px;
  color: var(--workbench-text-muted);
  background: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

.platform-counts strong {
  font-size: 14px;
  color: var(--workbench-text);
}

.storage-top {
  display: flex;
  gap: 6px;
  align-items: baseline;
}

.storage-top span {
  font-size: 22px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: var(--workbench-text);
}

.storage-top em {
  font-size: 12px;
  font-style: normal;
  font-variant-numeric: tabular-nums;
  color: var(--workbench-text-muted);
}

.storage-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  color: var(--workbench-text-muted);
}

@media (max-width: 1180px) {
  .side-column {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 920px) {
  .side-column {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 640px) {
  .side-column,
  .quick-grid {
    grid-template-columns: 1fr;
  }
}
</style>
