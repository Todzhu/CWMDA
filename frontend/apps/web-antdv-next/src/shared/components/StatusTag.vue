<script lang="ts" setup>
import { computed } from 'vue';

import { Tag } from 'antdv-next';

export interface StatusAppearance {
  color: string;
  label: string;
}

const DEFAULT_STATUS_MAP: Record<string, StatusAppearance> = {
  cancelled: { color: 'warning', label: '已取消' },
  cancelling: { color: 'warning', label: '取消中' },
  completed: { color: 'success', label: '已完成' },
  error: { color: 'error', label: '失败' },
  failed: { color: 'error', label: '失败' },
  in_progress: { color: 'processing', label: '进行中' },
  pending: { color: 'default', label: '等待中' },
  queued: { color: 'processing', label: '排队中' },
  running: { color: 'processing', label: '运行中' },
  skipped: { color: 'default', label: '已跳过' },
  success: { color: 'success', label: '成功' },
};

const props = withDefaults(
  defineProps<{
    customMap?: Record<string, StatusAppearance>;
    status?: null | string;
  }>(),
  {
    customMap: undefined,
    status: '',
  },
);

const resolved = computed<StatusAppearance>(() => {
  const key = String(props.status || '').trim().toLowerCase();
  if (!key) return { color: 'default', label: '未知' };
  return (
    props.customMap?.[key] ??
    DEFAULT_STATUS_MAP[key] ?? {
      color: 'default',
      label: props.status || '未知',
    }
  );
});
</script>

<template>
  <Tag :color="resolved.color" class="shared-status-tag">
    <slot>{{ resolved.label }}</slot>
  </Tag>
</template>

<style scoped>
.shared-status-tag {
  margin-inline-end: 0;
}
</style>
