<script lang="ts" setup>
import { Icon } from '@iconify/vue';
import { Button, Select } from 'antdv-next';

export interface RefreshOption {
  label: string;
  value: number;
}

withDefaults(
  defineProps<{
    description?: string;
    lastUpdated?: string;
    loading?: boolean;
    refreshInterval?: number;
    refreshOptions?: RefreshOption[];
    showRefreshSelect?: boolean;
    title: string;
  }>(),
  {
    description: '',
    lastUpdated: '',
    loading: false,
    refreshInterval: 0,
    refreshOptions: () => [
      { label: '手动刷新', value: 0 },
      { label: '5 秒', value: 5000 },
      { label: '15 秒', value: 15_000 },
      { label: '30 秒', value: 30_000 },
    ],
    showRefreshSelect: true,
  },
);

const emit = defineEmits<{
  (e: 'refresh'): void;
  (e: 'update:refreshInterval', value: number): void;
}>();
</script>

<template>
  <div class="shared-monitor-toolbar">
    <div class="shared-monitor-toolbar__heading">
      <h2>{{ title }}</h2>
      <p v-if="description">{{ description }}</p>
    </div>
    <div class="shared-monitor-toolbar__actions">
      <span v-if="lastUpdated" class="shared-monitor-toolbar__updated tabular-nums">
        更新于 {{ lastUpdated }}
      </span>
      <slot name="extra"></slot>
      <Select
        v-if="showRefreshSelect"
        :options="refreshOptions"
        :value="refreshInterval"
        class="shared-monitor-toolbar__select"
        @update:value="(val) => emit('update:refreshInterval', Number(val))"
      />
      <Button :loading="loading" @click="emit('refresh')">
        <Icon icon="lucide:rotate-cw" />
        刷新
      </Button>
    </div>
  </div>
</template>

<style scoped>
.shared-monitor-toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  align-items: center;
  justify-content: space-between;
  padding: 4px 0;
}

.shared-monitor-toolbar__heading h2 {
  margin: 0;
  font-size: 20px;
  font-weight: 600;
  color: var(--workbench-text);
}

.shared-monitor-toolbar__heading p {
  margin: 6px 0 0;
  font-size: 13px;
  color: var(--workbench-text-muted);
}

.shared-monitor-toolbar__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
}

.shared-monitor-toolbar__updated {
  font-size: 12px;
  color: var(--workbench-text-muted);
}

.shared-monitor-toolbar__select {
  width: 118px;
}
</style>
