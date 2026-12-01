<script setup lang="ts">
import { Button, InputSearch } from 'antdv-next';
import { IconifyIcon } from '@vben/icons';
import { ref } from 'vue';

defineProps<{
  selectedCount: number;
}>();

const emit = defineEmits(['search', 'view-change', 'upload', 'new-folder', 'batch-delete']);

const searchValue = ref('');
const viewMode = ref('list');

const onSearch = () => {
  emit('search', searchValue.value);
};

const onViewChange = (value: string) => {
  viewMode.value = value;
  emit('view-change', value);
};
</script>

<template>
  <div class="bg-card border-border mb-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border p-2.5">
    <!-- Left: Search & View Mode -->
    <div class="flex items-center gap-3">
      <InputSearch
        v-model:value="searchValue"
        placeholder="搜索文件..."
        allow-clear
        class="w-64"
        @search="onSearch"
      />
      <div class="bg-muted flex items-center rounded-lg p-1">
          <div
            class="flex cursor-pointer select-none items-center gap-1.5 rounded-md px-3 py-1 text-sm transition-colors"
            :class="viewMode === 'list' ? 'bg-card text-primary font-medium shadow-sm' : 'text-muted-foreground hover:text-foreground'"
            @click="onViewChange('list')"
          >
             <IconifyIcon icon="lucide:list" /> 列表
          </div>
          <div
            class="flex cursor-pointer select-none items-center gap-1.5 rounded-md px-3 py-1 text-sm transition-colors"
            :class="viewMode === 'grid' ? 'bg-card text-primary font-medium shadow-sm' : 'text-muted-foreground hover:text-foreground'"
            @click="onViewChange('grid')"
          >
             <IconifyIcon icon="lucide:layout-grid" /> 网格
          </div>
      </div>
    </div>

    <!-- Right: Actions -->
    <div class="flex items-center gap-2.5">
        <span v-if="selectedCount > 0" class="text-muted-foreground tabular-nums mr-1 text-sm">
            已选 {{ selectedCount }} 项
        </span>
        <Button
            v-if="selectedCount > 0"
            danger
            type="text"
            @click="emit('batch-delete')"
        >
            <template #icon><IconifyIcon icon="lucide:trash-2" /></template>
            批量删除
        </Button>
        <div class="bg-border mx-1 h-5 w-px"></div>
        <Button @click="emit('new-folder')">
            <template #icon><IconifyIcon icon="lucide:folder-plus" /></template>
            新建文件夹
        </Button>
        <Button type="primary" @click="emit('upload')">
            <template #icon><IconifyIcon icon="lucide:upload" /></template>
            上传
        </Button>
    </div>
  </div>
</template>
