<script lang="ts" setup>
import type { UserStatsRankingItem, UserStatsRankings } from '#/api';

import { computed, ref } from 'vue';

import { Card } from 'antdv-next';

const props = defineProps<{
  loading: boolean;
  rankings: UserStatsRankings;
}>();

const activeRankingKey = ref<keyof UserStatsRankings>('sc_pipeline');

const rankingTabs: Array<{
  key: keyof UserStatsRankings;
  title: string;
  unit: string;
}> = [
  { key: 'sc_pipeline', title: '单细胞分析', unit: '个' },
  { key: 'analysis_task', title: '分析任务', unit: '个' },
  { key: 'report', title: '报告生成', unit: '个' },
  { key: 'storage', title: '存储占用', unit: '' },
  { key: 'login', title: '登录次数', unit: '次' },
];

const currentRankingTab = computed(
  () =>
    rankingTabs.find((tab) => tab.key === activeRankingKey.value) ??
    rankingTabs[0]!,
);

const currentRankingItems = computed(() => {
  const list = props.rankings[activeRankingKey.value] || [];
  return list.slice(0, 8);
});

const maxRankingValue = computed(() => {
  const maxVal = Math.max(
    ...currentRankingItems.value.map((item) => Number(item.value) || 0),
    0,
  );
  return maxVal > 0 ? maxVal : 1;
});

const getRankingPercent = (item: UserStatsRankingItem) => {
  const val = Number(item.value) || 0;
  if (val <= 0) return 0;
  return Math.max(
    6,
    Math.min(100, Math.round((val / maxRankingValue.value) * 100)),
  );
};

const rankingValue = (item: UserStatsRankingItem, unit: string) => {
  if (item.value_text) return item.value_text;
  return `${item.value} ${unit}`.trim();
};
</script>

<template>
  <Card :loading="loading" class="ranking-card" title="用户活跃排行">
    <div class="ranking-tabs">
      <button
        v-for="tab in rankingTabs"
        :key="tab.key"
        :class="{ active: activeRankingKey === tab.key }"
        class="ranking-tab-btn"
        type="button"
        @click="activeRankingKey = tab.key"
      >
        {{ tab.title }}
      </button>
    </div>

    <div v-if="currentRankingItems.length === 0" class="ranking-empty">
      当前统计周期内暂无排行数据
    </div>

    <div v-else class="ranking-list">
      <div
        v-for="(item, index) in currentRankingItems"
        :key="`${activeRankingKey}-${item.username}-${index}`"
        class="ranking-item"
      >
        <span
          :class="{
            'rank-1': index === 0,
            'rank-2': index === 1,
            'rank-3': index === 2,
          }"
          class="ranking-badge tabular-nums"
        >
          {{ index + 1 }}
        </span>
        <div class="ranking-body">
          <div class="ranking-meta">
            <span class="ranking-name" :title="item.nickname || item.username">
              {{ item.nickname || item.username }}
              <small v-if="item.nickname && item.nickname !== item.username">
                @{{ item.username }}
              </small>
            </span>
            <span class="ranking-count tabular-nums">
              {{ rankingValue(item, currentRankingTab.unit) }}
            </span>
          </div>
          <div class="ranking-bar-track">
            <div
              :style="{ width: `${getRankingPercent(item)}%` }"
              class="ranking-bar-fill"
            />
          </div>
        </div>
      </div>
    </div>
  </Card>
</template>

<style scoped>
.ranking-card {
  min-width: 0;
}

.ranking-tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 4px;
  margin-bottom: 14px;
  background-color: var(--workbench-surface-subtle);
  border-radius: var(--radius-control);
}

.ranking-tab-btn {
  flex: 1 1 auto;
  padding: 5px 10px;
  font-size: 12px;
  font-weight: 500;
  color: var(--workbench-text-muted);
  cursor: pointer;
  background: transparent;
  border: none;
  border-radius: 6px;
  transition:
    color 150ms var(--ease-workbench),
    background-color 150ms var(--ease-workbench),
    box-shadow 150ms var(--ease-workbench);
}

.ranking-tab-btn:hover {
  color: hsl(var(--primary));
}

.ranking-tab-btn.active {
  font-weight: 600;
  color: hsl(var(--primary));
  background-color: var(--workbench-surface);
  box-shadow: 0 1px 2px rgb(16 24 40 / 8%);
}

.ranking-empty {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 260px;
  font-size: 13px;
  color: var(--workbench-text-muted);
}

.ranking-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.ranking-item {
  display: flex;
  gap: 10px;
  align-items: center;
}

.ranking-badge {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  width: 22px;
  height: 22px;
  font-size: 12px;
  font-weight: 600;
  color: var(--workbench-text-muted);
  background-color: var(--workbench-surface-subtle);
  border-radius: 6px;
}

.ranking-badge.rank-1 {
  color: hsl(var(--warning));
  background-color: var(--workbench-warning-soft);
}

.ranking-badge.rank-2 {
  color: hsl(var(--primary));
  background-color: var(--workbench-primary-soft);
}

.ranking-badge.rank-3 {
  color: hsl(var(--success));
  background-color: var(--workbench-success-soft);
}

.ranking-body {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
}

.ranking-meta {
  display: flex;
  gap: 8px;
  align-items: baseline;
  justify-content: space-between;
}

.ranking-name {
  min-width: 0;
  overflow: hidden;
  font-size: 13px;
  font-weight: 500;
  color: var(--workbench-text);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.ranking-name small {
  margin-left: 4px;
  font-size: 11px;
  font-weight: 400;
  color: var(--workbench-text-muted);
}

.ranking-count {
  flex: 0 0 auto;
  font-size: 13px;
  font-weight: 600;
  color: hsl(var(--primary));
}

.ranking-bar-track {
  height: 6px;
  overflow: hidden;
  background-color: var(--workbench-surface-subtle);
  border-radius: 999px;
}

.ranking-bar-fill {
  height: 100%;
  background-color: hsl(var(--primary));
  border-radius: 999px;
  transition: width 250ms var(--ease-workbench);
}
</style>
