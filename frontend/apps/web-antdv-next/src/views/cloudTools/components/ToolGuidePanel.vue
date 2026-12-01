<script lang="ts" setup>
import { computed } from 'vue';

import { Typography } from 'antdv-next';
import MarkdownIt from 'markdown-it';

const props = defineProps<{
  guideDoc?: null | string;
}>();

const markdown = new MarkdownIt({
  breaks: false,
  html: false,
  linkify: true,
});

const renderedGuideHtml = computed(() => {
  if (!props.guideDoc) return '';
  return markdown.render(props.guideDoc);
});
</script>

<template>
  <div class="guide-content">
    <div class="guide-card">
      <div
        v-if="renderedGuideHtml"
        class="guide-md-content vditor-reset"
        v-html="renderedGuideHtml"
      ></div>
      <Typography v-else class="guide-default">
        <Typography.Title :level="3">快速开始</Typography.Title>
        <Typography.Paragraph>
          欢迎使用在线分析工具。本工具支持多种格式的数据文件输入，并提供高度可配置的参数选项。
        </Typography.Paragraph>

        <Typography.Title :level="4">1. 数据准备</Typography.Title>
        <Typography.Paragraph>
          请准备符合以下要求的 CSV 或 Excel 文件：
          <ul>
            <li>第一行为表头（列名）</li>
            <li>第一列为样本或基因 ID</li>
            <li>数值数据必须为纯数字</li>
          </ul>
        </Typography.Paragraph>

        <Typography.Title :level="4">2. 参数设置</Typography.Title>
        <Typography.Paragraph>
          在右侧参数面板中配置分析参数：
          <ul>
            <li><strong>通用参数</strong>：包括图表标题、配色方案等。</li>
            <li><strong>特殊参数</strong>：根据分析方法设置的阈值、算法选项等。</li>
          </ul>
        </Typography.Paragraph>

        <Typography.Title :level="4">3. 查看结果</Typography.Title>
        <Typography.Paragraph>
          点击"提交分析"后，系统将在左侧面板生成交互式图表。您可以：
          <ul>
            <li>缩放和拖拽图表</li>
            <li>导出图片 (PNG/PDF)</li>
            <li>下载原始分析结果文件</li>
          </ul>
        </Typography.Paragraph>
      </Typography>
    </div>
  </div>
</template>

<style scoped>
.guide-content {
  display: flex;
  flex: 1;
  width: 100%;
  height: 100%;
  overflow-y: auto;
}

.guide-card {
  width: 100%;
  height: 100%;
  padding: 0;
  overflow-y: auto;
  background-color: var(--workbench-surface);
}

.guide-default {
  padding: 20px 28px;
}

.guide-md-content {
  width: 100%;
  padding: 20px 28px;
  font-size: 13px;
  line-height: 1.7;
  color: var(--workbench-text);
}

:deep(.guide-md-content h1),
:deep(.guide-md-content h4) {
  padding-bottom: 8px;
  margin-top: 0;
  margin-bottom: 12px;
  font-size: 15px;
  font-weight: 600;
  color: var(--workbench-text);
  border-bottom: 1px solid var(--workbench-border);
}

:deep(.guide-md-content h2),
:deep(.guide-md-content h5) {
  margin-top: 16px;
  margin-bottom: 8px;
  font-size: 14px;
  font-weight: 600;
  color: var(--workbench-text);
}

:deep(.guide-md-content h3),
:deep(.guide-md-content h6) {
  margin-top: 12px;
  margin-bottom: 6px;
  font-size: 13px;
  font-weight: 600;
  color: var(--workbench-text-muted);
}

:deep(.guide-md-content p) {
  margin-bottom: 12px;
}

:deep(.guide-md-content ul),
:deep(.guide-md-content ol) {
  padding-left: 24px;
  margin-bottom: 12px;
}

:deep(.guide-md-content li) {
  margin-bottom: 6px;
}

:deep(.guide-md-content code) {
  padding: 2px 6px;
  font-family: var(--font-mono);
  font-size: 12px;
  background-color: var(--workbench-code-bg);
  border-radius: 4px;
}

:deep(.guide-md-content pre) {
  padding: 16px;
  margin-bottom: 12px;
  overflow-x: auto;
  background-color: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-control);
}

:deep(.guide-md-content pre code) {
  display: block;
  padding: 0;
  overflow-x: auto;
  line-height: 1.7;
  white-space: pre;
  background: transparent;
  border-radius: 0;
}

:deep(.guide-md-content blockquote) {
  padding-left: 16px;
  margin: 12px 0;
  color: var(--workbench-text-muted);
  border-left: 3px solid hsl(var(--primary));
}

:deep(.guide-md-content table) {
  width: 100%;
  margin-bottom: 12px;
  overflow: hidden;
  font-size: 13px;
  border-collapse: collapse;
  border-radius: 6px;
}

:deep(.guide-md-content th),
:deep(.guide-md-content td) {
  padding: 8px 12px;
  text-align: left;
  border: 1px solid var(--workbench-border);
}

:deep(.guide-md-content th) {
  font-weight: 600;
  background-color: var(--workbench-surface-subtle);
}

:deep(.guide-md-content a) {
  color: hsl(var(--primary));
  text-decoration: none;
}

:deep(.guide-md-content a:hover) {
  text-decoration: underline;
}

:deep(.guide-md-content hr) {
  margin: 18px 0;
  border: none;
  border-top: 1px solid var(--workbench-border);
}
</style>
