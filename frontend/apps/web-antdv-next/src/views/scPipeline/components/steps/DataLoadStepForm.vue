<script lang="ts" setup>
import type { SampleInfo } from '../../types/pipeline';

import { ref, watch } from 'vue';

import { Icon } from '@iconify/vue';
import { Button, Input, Switch } from 'antdv-next';

import SampleTableEditor from '../SampleTableEditor.vue';

interface QcGeneSetEditor {
  genesText: string;
  key: string;
  name: string;
}

const props = defineProps<{
  disabled?: boolean;
  params: Record<string, unknown>;
  samples: SampleInfo[];
}>();

const emit = defineEmits<{
  (e: 'update:params', params: Record<string, unknown>): void;
  (e: 'update:samples', samples: SampleInfo[]): void;
}>();

const customQcEnabled = ref(false);
const customQcGeneSets = ref<QcGeneSetEditor[]>([]);
let lastEmittedQcKey = '';

const normalizeGenes = (value: string) => [
  ...new Set(
    value
      .replaceAll('，', ',')
      .split(/[\s,]+/)
      .map((gene) => gene.trim())
      .filter(Boolean),
  ),
];

watch(
  () => props.params.qc_gene_sets,
  (raw) => {
    const serialized = JSON.stringify(raw ?? []);
    if (serialized === lastEmittedQcKey) return;
    const rawGeneSets = Array.isArray(raw) ? raw : [];
    customQcEnabled.value = rawGeneSets.length > 0;
    customQcGeneSets.value = rawGeneSets
      .filter((item): item is Record<string, unknown> =>
        Boolean(item && typeof item === 'object'),
      )
      .map((item, index) => ({
        key: String(item.key || `custom_${index + 1}`),
        name: String(item.name || ''),
        genesText: Array.isArray(item.genes)
          ? item.genes.join(', ')
          : String(item.genes || ''),
      }));
  },
  { immediate: true },
);

const syncCustomQcGeneSets = () => {
  const qcGeneSets = customQcEnabled.value
    ? customQcGeneSets.value.map((item) => ({
        key: item.key,
        name: item.name.trim(),
        genes: normalizeGenes(item.genesText),
      }))
    : [];
  const serialized = JSON.stringify(qcGeneSets);
  if (serialized === JSON.stringify(props.params.qc_gene_sets ?? [])) return;
  lastEmittedQcKey = serialized;
  emit('update:params', { ...props.params, qc_gene_sets: qcGeneSets });
};

const addCustomQcGeneSet = () => {
  customQcGeneSets.value.push({
    key: `custom_${Date.now().toString(36)}_${customQcGeneSets.value.length + 1}`,
    name: `自定义基因集 ${customQcGeneSets.value.length + 1}`,
    genesText: '',
  });
  syncCustomQcGeneSets();
};

const handleCustomQcEnabledChange = (enabled: unknown) => {
  customQcEnabled.value = Boolean(enabled);
  if (customQcEnabled.value && customQcGeneSets.value.length === 0) {
    customQcGeneSets.value.push({
      key: `custom_${Date.now().toString(36)}_1`,
      name: '自定义基因集 1',
      genesText: '',
    });
  }
  syncCustomQcGeneSets();
};

const removeCustomQcGeneSet = (index: number) => {
  customQcGeneSets.value.splice(index, 1);
  syncCustomQcGeneSets();
};
</script>

<template>
  <div>
    <div class="sample-editor-title">
      <Icon icon="lucide:table" />
      样本分组
    </div>
    <SampleTableEditor
      :model-value="samples"
      @update:model-value="(val) => emit('update:samples', val)"
    />

    <section class="config-section qc-gene-set-section">
      <div class="section-title">
        <Icon icon="lucide:sliders-horizontal" />
        线粒体 / 核糖体基因前缀
      </div>
      <div class="qc-gene-set-row" style="margin-top: 8px">
        <Input
          :value="String(params.mt_prefix ?? 'MT-')"
          :disabled="disabled"
          addon-before="MT 前缀"
          placeholder="例如 MT-（小鼠常用 mt-）"
          @update:value="
            (val: string) =>
              emit('update:params', { ...params, mt_prefix: val })
          "
        />
        <Input
          :value="String(params.ribo_prefix ?? 'RPS,RPL')"
          :disabled="disabled"
          addon-before="Ribo 前缀"
          placeholder="逗号分隔，例如 RPS,RPL"
          @update:value="
            (val: string) =>
              emit('update:params', { ...params, ribo_prefix: val })
          "
        />
      </div>
    </section>

    <section class="config-section qc-gene-set-section">
      <div class="section-header qc-gene-set-header">
        <div>
          <div class="section-title">
            <Icon icon="lucide:dna" />
            自定义 QC 基因集
          </div>
          <div class="section-desc">
            mt/ribo 指标始终计算；开启后可额外计算指定基因集在每个细胞中的表达占比。
          </div>
        </div>
        <Switch
          :checked="customQcEnabled"
          :disabled="disabled"
          checked-children="开启"
          un-checked-children="关闭"
          @update:checked="handleCustomQcEnabledChange"
        />
      </div>
      <template v-if="customQcEnabled">
        <div class="qc-gene-set-note">
          基因名支持逗号、空格或换行分隔；导入时会校验每个集合实际匹配到的基因数。
        </div>
        <div
          v-for="(geneSet, index) in customQcGeneSets"
          :key="geneSet.key"
          class="qc-gene-set-row"
        >
          <Input
            v-model:value="geneSet.name"
            :disabled="disabled"
            aria-label="QC 基因集名称"
            placeholder="基因集名称，例如：红细胞基因"
            @change="syncCustomQcGeneSets"
          />
          <Input
            v-model:value="geneSet.genesText"
            :disabled="disabled"
            aria-label="QC 基因列表"
            placeholder="HBA1, HBA2, HBB"
            @change="syncCustomQcGeneSets"
          />
          <Button
            :disabled="disabled"
            aria-label="删除基因集"
            class="qc-gene-set-remove"
            size="small"
            @click="removeCustomQcGeneSet(index)"
          >
            <Icon icon="lucide:x" />
          </Button>
        </div>
        <Button
          :disabled="disabled"
          class="qc-gene-set-add"
          size="small"
          @click="addCustomQcGeneSet"
        >
          <Icon icon="lucide:plus" /> 添加基因集
        </Button>
      </template>
    </section>
  </div>
</template>

<style scoped>
.sample-editor-title {
  display: flex;
  gap: 6px;
  align-items: center;
  margin: 12px 0 8px;
  font-size: 13px;
  font-weight: 600;
  color: var(--workbench-text);
}

.config-section {
  padding: 14px;
  margin-bottom: 12px;
  background-color: var(--workbench-surface-subtle);
  border: 1px solid var(--workbench-border);
  border-radius: 10px;
}

.qc-gene-set-section {
  margin-top: 12px;
}

.section-header {
  display: flex;
  gap: 12px;
  align-items: flex-start;
  justify-content: space-between;
}

.section-title {
  display: flex;
  gap: 6px;
  align-items: center;
  font-size: 14px;
  font-weight: 600;
  color: var(--workbench-text);
}

.section-title :deep(svg) {
  color: hsl(var(--primary));
}

.section-desc {
  margin-top: 4px;
  font-size: 12px;
  line-height: 1.5;
  color: var(--workbench-text-muted);
}

.qc-gene-set-note {
  margin: 12px 0 10px;
  font-size: 12px;
  line-height: 1.6;
  color: var(--workbench-text-muted);
}

.qc-gene-set-row {
  display: grid;
  grid-template-columns: minmax(130px, 0.7fr) minmax(0, 1.8fr) 30px;
  gap: 8px;
  align-items: center;
  margin-top: 8px;
}

.qc-gene-set-remove {
  color: var(--workbench-text-muted);
}

.qc-gene-set-add {
  margin-top: 10px;
}
</style>
