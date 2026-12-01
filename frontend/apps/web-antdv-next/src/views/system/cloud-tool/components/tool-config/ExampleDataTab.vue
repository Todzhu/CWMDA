<script lang="ts" setup>
import type { ExampleItem } from './types';

import {
  Button,
  Card,
  Col,
  FormItem,
  Input,
  message,
  Popconfirm,
  Row,
  Upload,
} from 'antdv-next';

import { uploadToolExampleApi } from '#/api/analysis-tools';

const props = defineProps<{
  exampleItems: ExampleItem[];
}>();

const emit = defineEmits<{
  (e: 'add'): void;
  (e: 'remove', index: number): void;
}>();

const handleExampleUpload = async (index: number, file: File) => {
  const item = props.exampleItems[index];
  if (!item) return false;

  if (file.size > 1024 ** 3) {
    message.error('单个示例文件最大为 1 GB');
    return false;
  }
  item.uploading = true;

  try {
    const result = await uploadToolExampleApi(file);
    item.url = result.url;
    item.fileName = file.name;
    message.success(`${file.name} 上传成功`);
  } catch (error) {
    message.error(`${file.name} 上传失败`);
    console.error('Upload failed:', error);
  } finally {
    item.uploading = false;
  }

  return false;
};
</script>

<template>
  <div class="example-section">
    <div class="section-header">
      <span class="section-title">示例文件配置</span>
      <Button type="primary" @click="emit('add')"> + 添加示例 </Button>
    </div>

    <div v-if="props.exampleItems.length === 0" class="empty-tip">
      暂无示例数据，点击「添加示例」开始配置
    </div>

    <div class="example-list">
      <Card
        v-for="(item, index) in props.exampleItems"
        :key="index"
        class="example-card"
      >
        <template #title>
          <div class="card-title">
            <span>示例 {{ index + 1 }}</span>
            <Popconfirm title="确定删除?" @confirm="emit('remove', index)">
              <Button type="text" danger>删除</Button>
            </Popconfirm>
          </div>
        </template>

        <Row :gutter="16">
          <Col :span="12">
            <FormItem label="Key" class="form-item">
              <Input v-model:value="item.key" placeholder="对应输入文件 key" />
            </FormItem>
          </Col>
          <Col :span="12">
            <FormItem label="名称" class="form-item">
              <Input v-model:value="item.name" placeholder="示例名称" />
            </FormItem>
          </Col>
        </Row>

        <FormItem label="示例文件" class="form-item">
          <div class="file-upload-row">
            <Input
              v-model:value="item.url"
              class="file-url-input"
              placeholder="相对路径，如 scRNA/scTenifoldKnk/data/demo.rds"
            />
            <Upload
              :before-upload="(file: File) => handleExampleUpload(index, file)"
              :show-upload-list="false"
              accept=".csv,.txt,.xlsx,.xls,.tsv,.rds,.h5ad,.rda"
            >
              <Button :loading="item.uploading" size="small">
                {{ item.uploading ? '上传中...' : '上传' }}
              </Button>
            </Upload>
          </div>
          <div v-if="item.url" class="path-hint">
            完整 API 路径:
            {{
              item.url.startsWith('/api/')
                ? item.url
                : `/api/v1/sys/analysis-tools/tools/data/${item.url}`
            }}
          </div>
        </FormItem>

        <FormItem label="描述" class="form-item">
          <Input v-model:value="item.description" placeholder="示例数据说明" />
        </FormItem>
      </Card>
    </div>
  </div>
</template>

<style scoped>
.example-section {
  padding: 0 8px;
}

.section-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding-bottom: 16px;
  margin-bottom: 20px;
  border-bottom: 1px solid var(--workbench-border);
}

.section-title {
  font-size: 16px;
  font-weight: 600;
  color: var(--workbench-text);
}

.empty-tip {
  padding: 48px 24px;
  font-size: 14px;
  color: var(--workbench-text-muted);
  text-align: center;
  background: var(--workbench-surface-subtle);
  border: 2px dashed var(--workbench-border);
  border-radius: var(--radius-card);
}

.example-list {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.example-card {
  border: 1px solid var(--workbench-border);
  border-radius: var(--radius-card);
  transition: border-color 0.2s var(--ease-workbench);
}

.example-card:hover {
  border-color: hsl(var(--primary));
}

.card-title {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 15px;
  font-weight: 600;
  color: var(--workbench-text);
}

.form-item {
  margin-bottom: 16px !important;
}

.file-upload-row {
  display: flex;
  gap: 12px;
  align-items: center;
}

.file-url-input {
  flex: 1;
}

.path-hint {
  margin-top: 4px;
  font-family: var(--font-mono);
  font-size: 11px;
  color: var(--workbench-text-muted);
}
</style>
