<script setup lang="ts">
import type { FileItem } from '../types';

import { computed } from 'vue';

import { IconifyIcon } from '@vben/icons';

import { Card, Checkbox, Tooltip } from 'antdv-next';

import { getMyDataFileIcon, getMyDataIconColor } from '../utils';

interface Props {
  files: FileItem[];
  loading?: boolean;
  selectedKeys?: string[];
}

const props = withDefaults(defineProps<Props>(), {
  loading: false,
  selectedKeys: () => [],
});

const emit = defineEmits([
  'selection-change',
  'download',
  'delete',
  'enter',
  'preview',
]);

const selectedSet = computed(() => new Set(props.selectedKeys));

const toggleSelect = (file: FileItem) => {
  const next = new Set(selectedSet.value);
  if (next.has(file.id)) {
    next.delete(file.id);
  } else {
    next.add(file.id);
  }
  emit(
    'selection-change',
    props.files.filter((f) => next.has(f.id)),
  );
};

const isSelected = (id: string) => selectedSet.value.has(id);
</script>

<template>
  <div class="grid grid-cols-2 gap-4 md:grid-cols-4 lg:grid-cols-6">
    <Card
      v-for="file in files"
      :key="file.id"
      hoverable
      class="file-card group relative"
      :class="{ 'border-[#121212] ring-1 ring-[#ea580c]': isSelected(file.id) }"
      @dblclick="
        file.type === 'folder' ? emit('enter', file) : emit('preview', file)
      "
    >
      <!-- Selection Checkbox -->
      <Checkbox
        class="absolute left-2 top-2 z-10"
        :checked="isSelected(file.id)"
        @change="toggleSelect(file)"
      />

      <!-- File Icon -->
      <div class="flex flex-col items-center py-4">
        <IconifyIcon
          :icon="getMyDataFileIcon(file)"
          class="mb-3 text-5xl"
          :style="{ color: getMyDataIconColor(file) }"
        />
        <Tooltip :title="file.name">
          <div
            class="text-foreground w-full truncate px-2 text-center font-medium"
          >
            {{ file.name }}
          </div>
        </Tooltip>
        <div class="text-muted-foreground tabular-nums mt-1 text-xs">
          {{ file.size }}
        </div>
      </div>

      <!-- Actions on hover -->
      <div
        class="absolute bottom-2 right-2 flex gap-2 opacity-0 transition-opacity group-hover:opacity-100"
      >
        <Tooltip title="下载">
          <IconifyIcon
            icon="lucide:download"
            class="text-muted-foreground hover:text-primary cursor-pointer"
            @click.stop="emit('download', file)"
          />
        </Tooltip>
        <Tooltip title="删除">
          <IconifyIcon
            icon="lucide:trash-2"
            class="text-muted-foreground hover:text-destructive cursor-pointer"
            @click.stop="emit('delete', file)"
          />
        </Tooltip>
      </div>
    </Card>
  </div>
</template>

<style scoped>
.file-card:hover .absolute.bottom-2 {
  opacity: 1;
}
</style>
