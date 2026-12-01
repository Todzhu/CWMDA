<script lang="ts" setup>
import { AlertTriangle, Inbox, LoaderCircle } from 'lucide-vue-next';

export interface Props {
  variant?: 'empty' | 'error' | 'loading';
  title: string;
  description?: string;
  compact?: boolean;
}

withDefaults(defineProps<Props>(), {
  variant: 'empty',
  description: '',
  compact: false,
});
</script>

<template>
  <div
    class="workbench-state-panel"
    :class="[`is-${variant}`, `${variant}-state`, { 'is-compact': compact }]"
  >
    <div class="workbench-state-visual">
      <LoaderCircle
        v-if="variant === 'loading'"
        class="h-8 w-8 animate-spin"
      />
      <AlertTriangle v-else-if="variant === 'error'" class="h-8 w-8" />
      <Inbox v-else class="h-8 w-8" />
    </div>

    <div class="workbench-state-body">
      <div
        class="workbench-state-title"
        :class="variant === 'error' ? 'error-title' : `${variant}-title`"
      >
        {{ title }}
      </div>
      <div
        v-if="description"
        class="workbench-state-desc"
        :class="variant === 'error' ? 'error-desc' : `${variant}-desc`"
      >
        {{ description }}
      </div>
    </div>

    <div v-if="$slots.actions" class="workbench-state-actions">
      <slot name="actions"></slot>
    </div>
  </div>
</template>

<style scoped>
.workbench-state-panel {
  display: flex;
  flex-direction: column;
  gap: 16px;
  align-items: center;
  justify-content: center;
  width: 100%;
  min-height: 240px;
  padding: 32px 24px;
  text-align: center;
}

.workbench-state-panel.is-compact {
  min-height: 140px;
  padding: 20px 16px;
  background-color: var(--workbench-surface-subtle);
  border: 1px dashed var(--workbench-border);
  border-radius: var(--radius-card);
}

.workbench-state-visual {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 56px;
  height: 56px;
  color: var(--workbench-text-muted);
  background-color: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: 3px;
}

.is-error .workbench-state-visual {
  color: hsl(var(--destructive));
  background-color: var(--workbench-danger-soft);
  border-color: var(--workbench-danger-border);
}

.is-loading .workbench-state-visual {
  color: hsl(var(--primary));
  background-color: var(--workbench-primary-soft);
  border-color: var(--workbench-primary-border);
}

.workbench-state-body {
  display: flex;
  flex-direction: column;
  gap: 6px;
  max-width: 520px;
}

.workbench-state-title {
  font-size: 16px;
  font-weight: 600;
  color: var(--workbench-text);
}

.is-error .workbench-state-title {
  color: hsl(var(--destructive));
}

.workbench-state-desc {
  padding: 8px 12px;
  font-size: 13px;
  line-height: 1.6;
  color: var(--workbench-text-muted);
  word-break: break-word;
  white-space: pre-wrap;
}

.is-error .workbench-state-desc {
  color: hsl(var(--destructive));
  background-color: var(--workbench-danger-soft);
  border: 1px solid var(--workbench-danger-border);
  border-radius: var(--radius-control);
}

.workbench-state-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  justify-content: center;
}
</style>
