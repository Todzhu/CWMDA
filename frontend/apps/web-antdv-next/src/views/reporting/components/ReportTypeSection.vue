<script lang="ts" setup>
import type { Component } from 'vue';

import { Button } from 'antdv-next';
import { ArrowUpRight, Microscope } from 'lucide-vue-next';

export interface ReportTypeOption {
  badge?: string;
  description: string;
  icon: Component;
  label: string;
  value: string;
}

defineProps<{
  isSingleCellReport: boolean;
  options: ReportTypeOption[];
  selectedType: string;
}>();

const emit = defineEmits<{
  (e: 'openSingleCellModal'): void;
  (e: 'selectType', value: string): void;
}>();
</script>

<template>
  <section class="form-section type-section">
    <div class="section-heading">
      <span class="section-index">01</span>
      <h2 id="report-type-label">报告类型</h2>
      <span class="section-subtitle">选择对应组学报告模板</span>
    </div>

    <div
      class="type-grid"
      role="radiogroup"
      aria-labelledby="report-type-label"
    >
      <button
        v-for="option in options"
        :key="option.value"
        type="button"
        role="radio"
        class="type-card"
        :class="{ 'is-active': selectedType === option.value }"
        :aria-checked="selectedType === option.value"
        @click="emit('selectType', option.value)"
      >
        <div class="type-card__top">
          <span class="type-card__icon">
            <component :is="option.icon" :size="15" />
          </span>
          <strong class="type-card__title">{{ option.label }}</strong>
          <span v-if="option.badge" class="type-card__badge">
            {{ option.badge }}
          </span>
        </div>
        <p class="type-card__desc">{{ option.description }}</p>
      </button>
    </div>
  </section>

  <section
    v-if="isSingleCellReport"
    class="form-section"
    aria-labelledby="single-cell-entry-title"
  >
    <div class="single-cell-entry">
      <div class="single-cell-entry__icon" aria-hidden="true">
        <Microscope :size="20" />
      </div>
      <div class="single-cell-entry__content">
        <h2 id="single-cell-entry-title">单细胞质控使用独立创建向导</h2>
        <p>
          项目号、LIMS
          项目信息、样本范围与交付信息均在专用窗口中配置，普通组学分组表单不适用于此类型。
        </p>
        <ol class="single-cell-entry__steps" aria-label="创建步骤">
          <li><span>01</span>选择主项目</li>
          <li><span>02</span>确认项目与样本</li>
          <li><span>03</span>提交报告任务</li>
        </ol>
      </div>
      <Button
        type="primary"
        class="single-cell-entry__action"
        @click="emit('openSingleCellModal')"
      >
        打开单细胞创建窗口
        <ArrowUpRight :size="14" class="ml-1 inline-block" />
      </Button>
    </div>
  </section>
</template>

<style scoped>
.form-section {
  padding: 14px 20px 16px;
  border-bottom: 1px solid #dfdfd9;
}

.form-section:last-child {
  border-bottom: 0;
}

.section-heading {
  display: flex;
  gap: 8px;
  align-items: center;
  margin-bottom: 11px;
}

.section-index {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 20px;
  padding: 0 6px;
  font-family: var(--font-mono, 'Geist Mono', monospace);
  font-size: 11px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  color: #ea580c;
  background: #fff7f2;
  border: 1px solid #fed7aa;
  border-radius: 2px;
}

.section-heading h2 {
  margin: 0;
  font-size: 14px;
  font-weight: 700;
  line-height: 20px;
  color: #121212;
}

.section-subtitle {
  font-size: 12px;
  color: #787872;
}

.type-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 8px;
  width: 100%;
}

.type-card {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
  padding: 9px 11px;
  text-align: left;
  cursor: pointer;
  background: #ffffff;
  border: 1px solid #c8c8c2;
  border-radius: 2px;
  transition:
    border-color 140ms ease,
    background-color 140ms ease,
    box-shadow 140ms ease;
}

.type-card:hover {
  background: #f7f7f5;
  border-color: #787872;
}

.type-card.is-active {
  background: #fffaf7;
  border-color: #121212;
  box-shadow: inset 0 2px 0 #ea580c;
}

.type-card__top {
  display: flex;
  gap: 6px;
  align-items: center;
  min-width: 0;
}

.type-card__icon {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  color: #52524e;
  background: #f2f2ee;
  border-radius: 2px;
}

.type-card.is-active .type-card__icon {
  color: #ea580c;
  background: #ffedd5;
}

.type-card__title {
  overflow: hidden;
  font-size: 13px;
  font-weight: 600;
  line-height: 18px;
  color: #121212;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.type-card__badge {
  flex: 0 0 auto;
  padding: 1px 5px;
  margin-left: auto;
  font-size: 10px;
  font-weight: 600;
  line-height: 14px;
  color: #52524e;
  background: #f2f2ee;
  border: 1px solid #d4d4ce;
  border-radius: 2px;
}

.type-card.is-active .type-card__badge {
  color: #c2410c;
  background: #ffedd5;
  border-color: #fdba74;
}

.type-card__desc {
  margin: 0;
  overflow: hidden;
  font-size: 11px;
  line-height: 16px;
  color: #787872;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.single-cell-entry {
  display: flex;
  gap: 16px;
  align-items: center;
  padding: 16px 18px;
  background: #f7f7f5;
  border: 1px solid #c8c8c2;
  border-radius: 2px;
}

.single-cell-entry__icon {
  display: grid;
  flex: 0 0 40px;
  place-items: center;
  width: 40px;
  height: 40px;
  color: #ea580c;
  background: #fff7f2;
  border: 1px solid #fed7aa;
  border-radius: 2px;
}

.single-cell-entry__content {
  min-width: 0;
}

.single-cell-entry__content h2 {
  margin: 0;
  font-size: 14px;
  font-weight: 700;
  color: #121212;
}

.single-cell-entry__content p {
  max-width: 720px;
  margin: 4px 0 10px;
  font-size: 12px;
  line-height: 1.55;
  color: #52524e;
}

.single-cell-entry__steps {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 16px;
  padding: 0;
  margin: 0;
  list-style: none;
}

.single-cell-entry__steps li {
  display: inline-flex;
  gap: 6px;
  align-items: center;
  font-size: 12px;
  font-weight: 600;
  color: #121212;
}

.single-cell-entry__steps span {
  padding: 1px 5px;
  font-family: var(--font-mono, 'Geist Mono', monospace);
  font-size: 10px;
  color: #ea580c;
  background: #fff7f2;
  border: 1px solid #fed7aa;
  border-radius: 2px;
}

.single-cell-entry__action {
  flex: 0 0 auto;
  margin-left: auto;
  border-radius: 2px;
}

@media (max-width: 1280px) {
  .type-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 768px) {
  .form-section {
    padding: 14px 14px 16px;
  }

  .type-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .single-cell-entry {
    flex-direction: column;
    align-items: flex-start;
  }

  .single-cell-entry__action {
    width: 100%;
    margin-left: 0;
  }
}
</style>
