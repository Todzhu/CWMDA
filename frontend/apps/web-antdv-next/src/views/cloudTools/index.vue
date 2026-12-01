<script lang="ts" setup>
import type { AnalysisTool } from '#/api/analysis-tools';

import { onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { useRouter } from 'vue-router';

import { Page } from '@vben/common-ui';

import { Icon } from '@iconify/vue';
import {
  Checkbox,
  CheckboxGroup,
  Input,
  Pagination,
  RadioButton,
  RadioGroup,
  Spin,
} from 'antdv-next';

import {
  getAnalysisToolCategories,
  getAnalysisToolList,
} from '#/api/analysis-tools';
import WorkbenchStatePanel from '#/components/workbench/WorkbenchStatePanel.vue';
import WorkbenchStatusTag from '#/components/workbench/WorkbenchStatusTag.vue';

const router = useRouter();

// 获取 API 基础 URL
const apiBaseUrl = import.meta.env.VITE_GLOB_API_URL || '';

// 获取完整图片 URL（处理相对路径）
const getFullImageUrl = (url: null | string | undefined) => {
  if (!url) return '';
  // 如果已经是完整 URL 或者是图标标识，直接返回
  if (url.startsWith('http') || !url.includes('/')) {
    return url;
  }
  // 拼接 API 基础 URL
  return `${apiBaseUrl}${url}`;
};

const searchText = ref('');
const activeOmics = ref('all');
const activeFunc = ref<string[]>([]);
const currentPage = ref(1);
const pageSize = ref(12);
const total = ref(0);
const tools = ref<AnalysisTool[]>([]);
const loading = ref(false);

const omicsOptions = ref<string[]>([]);
const funcOptions = ref<string[]>([]);

// Fetch categories on mount
const fetchCategories = async () => {
  try {
    const res = await getAnalysisToolCategories();
    omicsOptions.value = res.omics;
    funcOptions.value = res.func;
  } catch (error) {
    console.error('Failed to fetch categories:', error);
  }
};

const fetchTools = async () => {
  loading.value = true;
  try {
    const res = await getAnalysisToolList({
      page: currentPage.value,
      size: pageSize.value,
      search: searchText.value || undefined,
      omics: activeOmics.value === 'all' ? undefined : activeOmics.value,
      func: activeFunc.value.length > 0 ? activeFunc.value : undefined,
    });

    tools.value = res.items;
    total.value = res.total;
  } catch (error) {
    console.error('Failed to fetch tools:', error);
  } finally {
    loading.value = false;
  }
};

// Watch filters and fetch data
let searchDebounceTimer: ReturnType<typeof setTimeout> | null = null;

watch(searchText, () => {
  if (searchDebounceTimer) {
    clearTimeout(searchDebounceTimer);
  }
  searchDebounceTimer = setTimeout(() => {
    if (currentPage.value !== 1) {
      currentPage.value = 1;
    } else {
      fetchTools();
    }
  }, 300);
});

watch([activeOmics, activeFunc, currentPage], () => {
  fetchTools();
});

onBeforeUnmount(() => {
  if (searchDebounceTimer) {
    clearTimeout(searchDebounceTimer);
    searchDebounceTimer = null;
  }
});

// Reset page when filters change
const resetPage = () => {
  currentPage.value = 1;
};

// Functions to handle filter changes
const handleOmicsChange = () => {
  resetPage();
};

const handleFuncChange = () => {
  resetPage();
};

// Navigate to tool detail page
const goToDetail = (toolId: number) => {
  router.push(`/analysis/tool/${toolId}`);
};

// Initial fetch
onMounted(() => {
  fetchCategories();
  fetchTools();
});
</script>

<template>
  <Page>
    <!-- Search Bar -->
    <div class="mb-4">
      <Input
        v-model:value="searchText"
        placeholder="搜索工具名称或关键词"
        size="large"
        class="w-full max-w-[460px]"
        allow-clear
        @press-enter="resetPage"
      >
        <template #suffix>
          <Icon
            icon="lucide:search"
            class="text-muted-foreground cursor-pointer text-base"
          />
        </template>
      </Input>
    </div>

    <!-- Filter Card -->
    <div class="workbench-surface mb-4 p-5">
      <!-- 组学分类 -->
      <div class="filter-row">
        <span class="filter-label">组学分类</span>
        <div class="filter-content">
          <RadioGroup
            v-model:value="activeOmics"
            button-style="solid"
            @change="handleOmicsChange"
          >
            <RadioButton value="all">全部</RadioButton>
            <RadioButton
              v-for="omics in omicsOptions"
              :key="omics"
              :value="omics"
            >
              {{ omics }}
            </RadioButton>
          </RadioGroup>
        </div>
      </div>

      <!-- 功能分类 -->
      <div class="filter-row">
        <span class="filter-label">功能分类</span>
        <div class="filter-content">
          <CheckboxGroup v-model:value="activeFunc" @change="handleFuncChange">
            <Checkbox v-for="func in funcOptions" :key="func" :value="func">
              {{ func }}
            </Checkbox>
          </CheckboxGroup>
        </div>
      </div>
    </div>

    <Spin :spinning="loading">
      <!-- 空状态提示 -->
      <WorkbenchStatePanel
        v-if="!loading && tools.length === 0"
        title="暂无符合条件的分析工具"
        description="可以尝试更换关键字或放宽组学、功能筛选条件"
      />

      <div
        v-else
        class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4"
      >
        <div
          v-for="tool in tools"
          :key="tool.id"
          class="tool-card group cursor-pointer"
          @click="goToDetail(tool.id)"
        >
          <!-- 顶部横向示例图展示窗 -->
          <div class="tool-preview">
            <img
              v-if="tool.icon && tool.icon.includes('/')"
              :src="getFullImageUrl(tool.icon)"
              class="preview-img"
              alt="预览图"
            />
            <div v-else class="tool-preview-fallback">
              <Icon
                :icon="tool.icon || 'lucide:bar-chart-3'"
                class="text-4xl"
                :style="{ color: tool.color || 'hsl(var(--primary))' }"
              />
            </div>
          </div>

          <!-- 底部内容区域 -->
          <div class="tool-content">
            <div>
              <!-- 分类标签 -->
              <div class="tool-tags">
                <WorkbenchStatusTag tone="primary" dot>
                  {{ tool.omics_category }}
                </WorkbenchStatusTag>
                <WorkbenchStatusTag v-if="tool.func_category" tone="neutral">
                  {{ tool.func_category }}
                </WorkbenchStatusTag>
              </div>

              <!-- 工具名称 -->
              <h3 class="tool-title">{{ tool.title }}</h3>
            </div>

            <!-- 描述 -->
            <p class="tool-description">
              {{ tool.description }}
            </p>

            <!-- 底部统计 -->
            <div class="tool-footer">
              <div class="tool-stats font-mono-code tabular-nums">
                <span class="tool-stat">
                  <Icon icon="lucide:eye" class="text-sm" />
                  <span>{{ tool.views }} 浏览</span>
                </span>
                <span class="tool-stat">
                  <Icon icon="lucide:star" class="text-sm" />
                  <span>{{ tool.stars }} 收藏</span>
                </span>
              </div>
              <span class="tool-enter">使用 →</span>
            </div>
          </div>
        </div>
      </div>
    </Spin>

    <div class="mt-6 flex justify-end">
      <Pagination
        v-model:current="currentPage"
        v-model:page-size="pageSize"
        :total="total"
        :show-total="(total) => `共 ${total} 条`"
        :show-size-changer="false"
      />
    </div>
  </Page>
</template>

<style scoped>
/* 筛选区域样式 */
.filter-row {
  display: flex;
  align-items: baseline;
  margin-bottom: 14px;
}

.filter-row:last-child {
  margin-bottom: 0;
}

.filter-label {
  flex-shrink: 0;
  width: 80px;
  font-size: 13px;
  font-weight: 600;
  color: var(--workbench-text);
}

.filter-content {
  display: flex;
  flex: 1;
  flex-wrap: wrap;
  gap: 8px;
}

/* 工具卡片 - 瑞士精密上图下文结构 */
.tool-card {
  position: relative;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  cursor: pointer;
  background-color: var(--workbench-surface);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-card);
  transition:
    border-color 160ms var(--ease-workbench),
    box-shadow 160ms var(--ease-workbench),
    transform 160ms var(--ease-workbench);
}

.tool-card::before {
  position: absolute;
  inset: 0 0 auto;
  z-index: 2;
  height: 2px;
  content: '';
  background-color: transparent;
  transition: background-color 160ms var(--ease-workbench);
}

.tool-card:hover {
  border-color: var(--workbench-border-strong);
  transform: translateY(-2px);
}

.tool-card:hover::before {
  background-color: var(--swiss-signal);
}

/* 顶部横向预览图展窗（纯白无缝融合科研白底图表） */
.tool-preview {
  display: flex;
  flex-shrink: 0;
  align-items: center;
  justify-content: center;
  box-sizing: border-box;
  width: 100%;
  height: 176px;
  padding: 10px 14px;
  overflow: hidden;
  background-color: #ffffff;
  border-bottom: 1px solid var(--workbench-border);
}

.preview-img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: contain;
  object-position: center;
  transition: transform 240ms var(--ease-workbench);
}

.tool-card:hover .preview-img {
  transform: scale(1.03);
}

.tool-preview-fallback {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 100%;
  height: 100%;
  background-color: var(--workbench-surface-subtle);
  background-image:
    linear-gradient(rgb(18 18 18 / 3.5%) 1px, transparent 1px),
    linear-gradient(90deg, rgb(18 18 18 / 3.5%) 1px, transparent 1px);
  background-size: 16px 16px;
}

/* 底部内容区域 */
.tool-content {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 8px;
  justify-content: space-between;
  min-width: 0;
  padding: 14px 16px;
  background-color: var(--workbench-surface-subtle);
}

.tool-card:hover .tool-content {
  background-color: var(--workbench-surface);
}

/* 标题 */
.tool-title {
  margin: 8px 0 0;
  overflow: hidden;
  font-size: 15px;
  font-weight: 700;
  line-height: 1.4;
  color: var(--workbench-text);
  text-overflow: ellipsis;
  white-space: nowrap;
}

/* 分类标签 */
.tool-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

/* 描述 */
.tool-description {
  display: -webkit-box;
  min-height: 38px;
  margin: 0;
  overflow: hidden;
  -webkit-line-clamp: 2;
  font-size: 12.5px;
  line-height: 1.5;
  color: var(--workbench-text-secondary);
  -webkit-box-orient: vertical;
}

/* 底部统计 */
.tool-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-top: 10px;
  border-top: 1px solid var(--workbench-border-soft);
}

.tool-stats {
  display: flex;
  gap: 14px;
}

.tool-stat {
  display: flex;
  gap: 4px;
  align-items: center;
  font-size: 11.5px;
  color: var(--workbench-text-muted);
}

.tool-enter {
  font-size: 12px;
  font-weight: 600;
  color: var(--workbench-text-muted);
  transition: color 160ms var(--ease-workbench);
}

.tool-card:hover .tool-enter {
  color: var(--swiss-signal);
}
</style>
