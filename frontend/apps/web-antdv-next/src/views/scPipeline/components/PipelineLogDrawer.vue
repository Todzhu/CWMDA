<script lang="ts" setup>
import type { StepState } from '../types/pipeline';

import { Icon } from '@iconify/vue';
import { Button, Drawer, message, Tag } from 'antdv-next';

import { STEP_LABELS } from '../types/pipeline';

const props = defineProps<{
  logs: string[];
  open: boolean;
  statusColor: string;
  statusText: string;
  step: null | StepState;
}>();

const emit = defineEmits<{
  (e: 'update:open', value: boolean): void;
}>();

const copyLogs = async () => {
  const text = props.logs.join('\n');
  if (!text) return;
  try {
    await navigator.clipboard.writeText(text);
    message.success('日志已复制到剪贴板');
  } catch {
    message.warning('复制失败，请手动选择复制');
  }
};
</script>

<template>
  <Drawer
    :open="open"
    title="运行日志"
    placement="right"
    :width="560"
    @update:open="(val) => emit('update:open', val)"
  >
    <template #extra>
      <Button size="small" @click="copyLogs">
        <Icon icon="lucide:copy" />
        复制日志
      </Button>
    </template>
    <div v-if="step" class="log-drawer">
      <div class="log-meta">
        <Tag :color="statusColor">{{ statusText }}</Tag>
        <span>{{ STEP_LABELS[step.stepType] || step.stepType }}</span>
        <span class="log-line-count">共 {{ logs.length }} 行</span>
      </div>
      <pre class="log-content">{{ logs.join('\n') }}</pre>
    </div>
  </Drawer>
</template>

<style scoped>
.log-drawer {
  display: flex;
  flex-direction: column;
  gap: 12px;
  height: 100%;
}

.log-meta {
  display: flex;
  gap: 8px;
  align-items: center;
  color: var(--workbench-text-muted);
}

.log-line-count {
  margin-left: auto;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  color: var(--workbench-text-muted);
}

.log-content {
  min-height: 420px;
  max-height: calc(100vh - 170px);
  padding: 12px 14px;
  margin: 0;
  overflow: auto;
  font-family: var(--font-mono);
  font-size: 12px;
  line-height: 1.7;
  color: var(--workbench-terminal-fg);
  word-break: break-word;
  white-space: pre-wrap;
  background-color: var(--workbench-terminal-bg);
  border: 1px solid var(--workbench-terminal-border);
  border-radius: var(--radius-control);
}
</style>
