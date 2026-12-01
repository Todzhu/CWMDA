<script lang="ts" setup>
import { nextTick, ref, watch } from 'vue';

import { Icon } from '@iconify/vue';
import { Button, message } from 'antdv-next';

const props = defineProps<{
  loading: boolean;
  logs: string[];
}>();

const liveLogRef = ref<HTMLElement | null>(null);

watch(
  () => props.logs.length,
  async () => {
    await nextTick();
    if (liveLogRef.value) {
      liveLogRef.value.scrollTop = liveLogRef.value.scrollHeight;
    }
  },
);

const copyLiveLogs = async () => {
  const text = props.logs.join('\n');
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
    message.success?.('日志已复制到剪贴板');
  } catch {
    message.warning('复制失败，请手动选择复制');
  }
};
</script>

<template>
  <div class="live-log-view">
    <div class="live-log-header">
      <div class="live-log-title">
        <Icon
          :icon="loading ? 'lucide:loader-circle' : 'lucide:file-check-2'"
          :class="{ spinning: loading }"
        />
        <span>{{ loading ? '正在执行分析' : '运行日志' }}</span>
      </div>
      <div class="live-log-actions">
        <span class="live-log-count">{{ logs.length }} 条日志</span>
        <Button size="small" @click="copyLiveLogs">
          <Icon icon="lucide:copy" />
          复制日志
        </Button>
      </div>
    </div>
    <pre ref="liveLogRef" class="live-log-content">{{ logs.join('\n') }}</pre>
  </div>
</template>

<style scoped>
.live-log-view {
  display: flex;
  flex: 1;
  flex-direction: column;
  min-height: 360px;
  overflow: hidden;
  background-color: var(--workbench-surface);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

.live-log-header {
  display: flex;
  gap: 12px;
  align-items: center;
  justify-content: space-between;
  padding: 12px 14px;
  background-color: var(--workbench-surface-subtle);
  border-bottom: 1px solid var(--workbench-border);
}

.live-log-title {
  display: flex;
  gap: 8px;
  align-items: center;
  font-size: 14px;
  font-weight: 600;
  color: var(--workbench-text);
}

.live-log-title :deep(svg) {
  color: hsl(var(--primary));
}

.live-log-actions {
  display: flex;
  gap: 10px;
  align-items: center;
}

.live-log-count {
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  color: var(--workbench-text-muted);
}

.live-log-content {
  flex: 1;
  min-height: 0;
  padding: 14px;
  margin: 0;
  overflow: auto;
  font-family: var(--font-mono);
  font-size: 12px;
  line-height: 1.7;
  color: var(--workbench-terminal-fg);
  word-break: break-word;
  white-space: pre-wrap;
  background-color: var(--workbench-terminal-bg);
}

.spinning {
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

@media (max-width: 640px) {
  .live-log-view {
    min-height: 260px;
  }

  .live-log-header {
    flex-direction: column;
    gap: 6px;
    align-items: flex-start;
  }
}
</style>
