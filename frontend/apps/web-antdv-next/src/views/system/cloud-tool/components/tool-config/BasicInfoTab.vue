<script lang="ts" setup>
import type { BasicInfoState } from './types';

import { MarkdownEditor } from '@vben/common-ui';

import { Col, Form, FormItem, Input, Row, Select, SelectOption, Switch } from 'antdv-next';

import ExecutionEnvCard from './ExecutionEnvCard.vue';

const props = defineProps<{
  basicInfo: BasicInfoState;
}>();
</script>

<template>
  <Form layout="vertical" class="basic-form">
    <Row :gutter="16">
      <Col :span="12">
        <FormItem label="执行引擎">
          <Select v-model:value="props.basicInfo.runner_type">
            <SelectOption value="r_script">R Script</SelectOption>
            <SelectOption value="python">Python</SelectOption>
            <SelectOption value="snakemake">Snakemake</SelectOption>
          </Select>
        </FormItem>
      </Col>
      <Col :span="12">
        <FormItem label="脚本路径">
          <Input
            v-model:value="props.basicInfo.script_path"
            placeholder="scripts/go_enrichment.R"
          />
        </FormItem>
      </Col>
    </Row>

    <Row :gutter="16">
      <Col :span="12">
        <FormItem label="提交后跳转到任务中心">
          <Switch v-model:checked="props.basicInfo.is_long_running" />
          <span class="switch-hint">
            {{
              props.basicInfo.is_long_running
                ? '是 - 适合长时间任务'
                : '否 - 在当前页面等待结果'
            }}
          </span>
        </FormItem>
      </Col>
    </Row>

    <ExecutionEnvCard :basic-info="props.basicInfo" />

    <FormItem label="视频教程" style="margin-top: 16px">
      <Input
        v-model:value="props.basicInfo.video_url"
        placeholder="视频教程链接 (如 Bilibili/YouTube)"
      />
    </FormItem>
    <FormItem label="使用指南 (Markdown)">
      <div class="md-editor-wrapper">
        <MarkdownEditor
          v-model:value="props.basicInfo.guide_doc"
          :height="320"
          mode="wysiwyg"
        />
      </div>
    </FormItem>
  </Form>
</template>

<style scoped>
.basic-form {
  max-width: 100%;
}

.md-editor-wrapper {
  overflow: hidden;
  border: 1px solid var(--workbench-border);
  border-radius: 6px;
}

.md-editor-wrapper :deep(.vditor) {
  border: none;
}

.switch-hint {
  margin-left: 12px;
  font-size: 12px;
  color: var(--workbench-text-muted);
}
</style>
