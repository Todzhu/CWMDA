<script lang="ts" setup>
import { Icon } from '@iconify/vue';
import { Button, Space } from 'antdv-next';

import WorkbenchStatePanel from '#/components/workbench/WorkbenchStatePanel.vue';

import ResultRenderer from './ResultRenderer.vue';
import ToolGuidePanel from './ToolGuidePanel.vue';

defineProps<{
  analyzing: boolean;
  cancellingTask: boolean;
  errorMessage: string;
  guideDoc?: null | string;
  hasOutputConfig: boolean;
  hasResult: boolean;
  outputConfig: any;
  outputDir: string;
  requestFailureStage: 'status' | 'submit' | null;
  savingToMyData: boolean;
  showGuide: boolean;
  taskCancelled: boolean;
  taskFailed: boolean;
  taskId: string;
}>();

const emit = defineEmits<{
  (e: 'cancelTask'): void;
  (e: 'download'): void;
  (e: 'openGuide'): void;
  (e: 'openTaskCenter'): void;
  (e: 'previewResult'): void;
  (e: 'resubmit'): void;
  (e: 'saveToMyData'): void;
}>();
</script>

<template>
  <div class="result-panel">
    <div class="panel-header">
      <div class="panel-title-group">
        <Icon icon="lucide:bar-chart-2" class="panel-header-icon" />
        <span class="panel-header-text">分析结果</span>
      </div>
      <Space>
        <Button
          :type="showGuide ? 'primary' : 'text'"
          size="small"
          @click="emit('openGuide')"
        >
          <Icon icon="lucide:book-open" /> 使用指南
        </Button>
        <Button
          :type="!showGuide ? 'primary' : 'text'"
          :ghost="false"
          size="small"
          @click="emit('previewResult')"
        >
          <Icon icon="lucide:eye" />
          {{ hasResult ? '查看结果' : '结果预览' }}
        </Button>
        <div class="v-divider"></div>
        <Button
          v-if="hasResult && taskId"
          size="small"
          :loading="savingToMyData"
          @click="emit('saveToMyData')"
        >
          <Icon icon="lucide:save" /> 保存到我的数据
        </Button>
        <Button type="primary" size="small" @click="emit('download')">
          <Icon icon="lucide:download" /> 下载
        </Button>
      </Space>
    </div>

    <div class="result-content">
      <WorkbenchStatePanel
        v-if="analyzing"
        variant="loading"
        title="正在进行数据分析"
        description="后台正在执行计算任务，请耐心等待或可随时取消"
      >
        <template v-if="taskId" #actions>
          <Button
            danger
            size="small"
            :loading="cancellingTask"
            @click="emit('cancelTask')"
          >
            <Icon icon="lucide:square" /> 取消任务
          </Button>
        </template>
      </WorkbenchStatePanel>

      <ToolGuidePanel v-else-if="showGuide" :guide-doc="guideDoc" />

      <ResultRenderer
        v-else-if="hasResult && hasOutputConfig && !errorMessage"
        :config="outputConfig"
        :output-dir="outputDir"
        :task-id="taskId"
      />

      <WorkbenchStatePanel
        v-else-if="hasResult && !hasOutputConfig && !errorMessage"
        variant="empty"
        title="分析已完成"
        description="该工具暂无在线可视化视图，请点击右上角「下载」或「保存到我的数据」获取结果文件。"
      />

      <WorkbenchStatePanel
        v-else-if="taskFailed || taskCancelled || requestFailureStage"
        variant="error"
        :title="
          taskCancelled
            ? '任务已取消'
            : taskFailed
              ? '分析失败'
              : requestFailureStage === 'status'
                ? '查询任务状态失败'
                : '提交失败'
        "
        :description="errorMessage || undefined"
      >
        <template #actions>
          <template v-if="requestFailureStage === 'status'">
            <div class="flex flex-col items-center gap-2">
              <span class="text-muted-foreground text-xs">
                任务 {{ taskId }} 已提交，请到我的任务查看状态。
              </span>
              <Button type="primary" @click="emit('openTaskCenter')">
                我的任务
              </Button>
            </div>
          </template>
          <Button v-else type="primary" @click="emit('resubmit')">
            <Icon icon="lucide:rotate-cw" />
            {{ taskFailed ? '重新分析' : '重新提交' }}
          </Button>
        </template>
      </WorkbenchStatePanel>

      <WorkbenchStatePanel
        v-else
        variant="empty"
        title="暂无分析结果"
        description="请先在右侧上传数据、调整参数，然后点击“提交分析”"
      />
    </div>
  </div>
</template>

<style scoped>
.result-panel {
  display: flex;
  flex: 1;
  flex-direction: column;
  overflow: hidden;
  background-color: var(--workbench-surface);
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-card);
}

.panel-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 20px;
  background-color: var(--workbench-surface);
  border-bottom: 1px solid var(--workbench-border);
}

.panel-title-group {
  display: flex;
  gap: 8px;
  align-items: center;
  font-size: 15px;
  font-weight: 600;
  color: var(--workbench-text);
}

.panel-header-icon {
  font-size: 18px;
  color: var(--workbench-text-muted);
}

.v-divider {
  width: 1px;
  height: 16px;
  margin: 0 4px;
  background-color: var(--workbench-border);
}

.result-content {
  display: flex;
  flex: 1;
  min-height: 0;
  overflow: hidden;
  background-color: var(--workbench-surface);
}

.result-content:has(.workbench-state-panel),
.result-content:has(.chart-container) {
  align-items: center;
  justify-content: center;
  padding: 32px;
}

@media (max-width: 1024px) {
  .result-panel {
    flex: none;
    height: 600px;
  }
}
</style>
