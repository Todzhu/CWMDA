<script lang="ts" setup>
export type StatusTone = 'danger' | 'neutral' | 'primary' | 'success' | 'warning';

withDefaults(
  defineProps<{
    dot?: boolean;
    tone?: StatusTone;
  }>(),
  {
    dot: false,
    tone: 'neutral',
  },
);
</script>

<template>
  <span class="workbench-status-tag" :class="`tone-${tone}`">
    <span v-if="dot" class="workbench-status-dot"></span>
    <slot></slot>
  </span>
</template>

<style scoped>
.workbench-status-tag {
  display: inline-flex;
  gap: 6px;
  align-items: center;
  padding: 2px 8px;
  font-size: 11.5px;
  font-weight: 600;
  line-height: 18px;
  white-space: nowrap;
  border: 1px solid transparent;
  border-radius: 2px;
}

.workbench-status-dot {
  flex-shrink: 0;
  width: 6px;
  height: 6px;
  background-color: currentcolor;
  border-radius: 50%;
}

.tone-neutral {
  color: var(--workbench-text-secondary);
  background-color: var(--workbench-surface-subtle);
  border-color: var(--workbench-border);
}

.tone-primary {
  color: var(--swiss-signal);
  background-color: var(--workbench-primary-soft);
  border-color: var(--workbench-primary-border);
}

.tone-success {
  color: #15803d;
  background-color: var(--workbench-success-soft);
  border-color: var(--workbench-success-border);
}

.tone-warning {
  color: #b45309;
  background-color: var(--workbench-warning-soft);
  border-color: var(--workbench-warning-border);
}

.tone-danger {
  color: #dc2626;
  background-color: var(--workbench-danger-soft);
  border-color: var(--workbench-danger-border);
}
</style>
