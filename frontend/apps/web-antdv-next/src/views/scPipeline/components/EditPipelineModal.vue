<script lang="ts" setup>
/**
 * 编辑单细胞分析项目信息对话框
 */
import type { PipelineState } from '../types/pipeline';

import { reactive, ref, watch } from 'vue';

import { Form, FormItem, Input, message, Modal, Select, TextArea } from 'antdv-next';

import { updatePipelineApi } from '#/api/sc-pipeline';

const props = defineProps<{
  open: boolean;
  pipeline: null | PipelineState;
}>();

const emit = defineEmits<{
  (e: 'update:open', value: boolean): void;
  (e: 'updated', pipelineId: string): void;
}>();

const editFormRef = ref();
const editLoading = ref(false);

const editForm = reactive({
  name: '',
  species: 'human',
  description: '',
});

const speciesOptions = [
  { value: 'human', label: '人类 (Homo sapiens)' },
  { value: 'mouse', label: '小鼠 (Mus musculus)' },
];

const editFormRules = {
  name: [
    { required: true, message: '请输入项目名称', trigger: 'blur' },
    { min: 2, max: 50, message: '名称长度为 2-50 个字符', trigger: 'blur' },
  ],
  species: [{ required: true, message: '请选择样本物种', trigger: 'change' }],
};

watch(
  [() => props.open, () => props.pipeline],
  ([isOpen, pipeline]) => {
    if (!isOpen || !pipeline) return;
    const metadata = pipeline.metadata || {};
    Object.assign(editForm, {
      name: pipeline.name,
      species: pipeline.species || (metadata.species as string) || 'human',
      description: pipeline.description || (metadata.description as string) || '',
    });
  },
  { immediate: true },
);

const handleEditConfirm = async () => {
  if (!props.pipeline) return;

  try {
    await editFormRef.value?.validate();
    editLoading.value = true;

    await updatePipelineApi(props.pipeline.id, {
      name: editForm.name,
      species: editForm.species,
      description: editForm.description,
    });

    message.success('项目信息已更新');
    emit('update:open', false);
    emit('updated', props.pipeline.id);
  } catch (error: any) {
    if (error?.errorFields) {
      return;
    }
    message.error('更新失败');
  } finally {
    editLoading.value = false;
  }
};

const handleEditCancel = () => {
  emit('update:open', false);
};
</script>

<template>
  <Modal
    :open="props.open"
    title="编辑项目信息"
    :confirm-loading="editLoading"
    :width="520"
    @update:open="(val: boolean) => emit('update:open', val)"
    @ok="handleEditConfirm"
    @cancel="handleEditCancel"
  >
    <Form
      ref="editFormRef"
      :model="editForm"
      :rules="editFormRules"
      layout="vertical"
      class="edit-form"
    >
      <FormItem label="项目名称" name="name">
        <Input
          v-model:value="editForm.name"
          placeholder="例如：PBMC 3K 单细胞分析"
          :maxlength="50"
          show-count
        />
      </FormItem>

      <FormItem label="样本物种" name="species">
        <Select
          v-model:value="editForm.species"
          :options="speciesOptions"
          placeholder="选择样本物种"
        />
      </FormItem>

      <FormItem label="项目描述" name="description">
        <TextArea
          v-model:value="editForm.description"
          placeholder="可选，简要描述项目目的或备注信息"
          :rows="3"
          :maxlength="200"
          show-count
        />
      </FormItem>
    </Form>
  </Modal>
</template>

<style scoped>
.edit-form {
  padding-top: 8px;
}

.edit-form :deep(.ant-form-item-label) {
  font-weight: 500;
}
</style>
