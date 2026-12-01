/**
 * 单细胞分析步骤参数定义
 */
import type { CellTypistModelItem, StepSchemasResponse } from '#/api/sc-pipeline';
import type { ParamSchema, StepDefinition, StepType } from '../types/pipeline';

const dataLoadSchema: ParamSchema = {
  type: 'object',
  properties: {},
  order: [],
};

const cellFilterSchema: ParamSchema = {
  type: 'object',
  properties: {
    min_genes: {
      type: 'integer',
      title: 'min_genes',
      description: '去除表达基因数低于该阈值的细胞',
      default: 200,
      minimum: 0,
      maximum: 5000,
      step: 1,
      widget: 'integer-stepper',
      group: '细胞过滤',
    },
    min_cells: {
      type: 'integer',
      title: 'min_cells',
      description: '去除低于该细胞数表达的基因',
      default: 10,
      minimum: 0,
      maximum: 2000,
      step: 1,
      widget: 'integer-stepper',
      group: '基因过滤',
    },
    pct_counts_mt: {
      type: 'integer',
      title: 'pct_counts_mt',
      description: '线粒体基因比例上限',
      default: 20,
      minimum: 0,
      maximum: 100,
      step: 1,
      widget: 'integer-stepper',
      group: '细胞过滤',
    },
    pct_counts_ribo: {
      type: 'integer',
      title: 'pct_counts_ribo',
      description: '核糖体基因比例上限',
      default: 30,
      minimum: 0,
      maximum: 100,
      step: 1,
      widget: 'integer-stepper',
      group: '细胞过滤',
    },
    max_genes: {
      type: 'integer',
      title: 'max_genes',
      description: '表达基因数上限，用于过滤疑似双细胞',
      default: 7000,
      minimum: 500,
      maximum: 20000,
      step: 1,
      widget: 'integer-stepper',
      group: '细胞过滤',
    },
    total_counts: {
      type: 'integer',
      title: 'total_counts',
      description: '总 UMI/read counts 上限，用于过滤异常高计数细胞',
      default: 25_000,
      minimum: 1_000,
      maximum: 200_000,
      step: 100,
      widget: 'integer-stepper',
      group: '细胞过滤',
    },
    doublet_rate: {
      type: 'integer',
      title: 'doublet_rate(%)',
      description: 'Scrublet 期望双细胞比例',
      default: 5,
      minimum: 0,
      maximum: 100,
      step: 1,
      widget: 'integer-stepper',
      group: '双细胞过滤',
    },
    doublet_score: {
      type: 'number',
      title: 'doublet_score',
      description: 'Scrublet 双细胞判定分数阈值',
      default: 0.25,
      minimum: 0,
      maximum: 1,
      step: 0.01,
      widget: 'number-stepper',
      group: '双细胞过滤',
    },
  },
  order: [
    'min_genes',
    'min_cells',
    'pct_counts_mt',
    'pct_counts_ribo',
    'max_genes',
    'total_counts',
    'doublet_rate',
    'doublet_score',
  ],
};

const clusterSchema: ParamSchema = {
  type: 'object',
  properties: {
    cluster_method: {
      type: 'string',
      title: 'cluster_method',
      description: '图聚类算法',
      enum: ['louvain', 'leiden'],
      default: 'leiden',
      group: '聚类设置',
    },
    n_hvg: {
      type: 'integer',
      title: 'n_hvg',
      description: '高变基因（HVG）筛选数量',
      default: 2000,
      minimum: 200,
      maximum: 10000,
      step: 100,
      widget: 'integer-stepper',
      group: '降维设置',
    },
    n_pcs: {
      type: 'integer',
      title: 'n_pcs',
      description: '用于邻域图构建的主成分数量',
      default: 20,
      minimum: 5,
      maximum: 50,
      step: 1,
      widget: 'integer-stepper',
      group: '降维设置',
    },
    n_neighbors: {
      type: 'integer',
      title: 'n_neighbors',
      description: '邻域图近邻数量',
      default: 20,
      minimum: 10,
      maximum: 50,
      step: 1,
      widget: 'integer-stepper',
      group: '聚类设置',
    },
    resolution: {
      type: 'number',
      title: 'resolution',
      description: '聚类分辨率（仅修改分辨率或聚类方法时将直接复用已有降维结果秒级重算）',
      default: 0.5,
      minimum: 0.1,
      maximum: 2,
      step: 0.1,
      widget: 'number-stepper',
      group: '聚类设置',
    },
    batch_effect: {
      type: 'string',
      title: '批次校正',
      description: '多样本合并分析时选择是否去除批次效应',
      enum: ['none', 'bbknn', 'harmony'],
      disabledEnum: ['bbknn'],
      default: 'none',
      group: '批次处理',
    },
    regress_out: {
      type: 'boolean',
      title: 'regress_out',
      description: '是否对总 counts 和线粒体比例进行线性回归校正（默认关闭，开启后耗时较长）',
      default: false,
      group: '降维设置',
    },
    compute_tsne: {
      type: 'boolean',
      title: 'compute_tsne',
      description: '是否计算并生成 t-SNE 降维图',
      default: true,
      group: '降维设置',
    },
  },
  order: [
    'cluster_method',
    'n_hvg',
    'n_pcs',
    'n_neighbors',
    'resolution',
    'batch_effect',
    'regress_out',
    'compute_tsne',
  ],
};

const markerGeneSchema: ParamSchema = {
  type: 'object',
  properties: {
    method: {
      type: 'string',
      title: 'rank_genes_groups_method',
      description: 'Marker Gene 计算方法',
      enum: ['wilcoxon', 't-test'],
      default: 'wilcoxon',
      group: '差异分析',
    },
    logfc: {
      type: 'number',
      title: 'log2fc',
      description: '差异基因 log fold change 过滤阈值',
      default: 1,
      minimum: 0,
      maximum: 10,
      step: 0.1,
      widget: 'number-stepper',
      group: '筛选阈值',
    },
    fdr: {
      type: 'number',
      title: 'fdr',
      description: '差异基因 FDR 过滤阈值',
      default: 0.05,
      minimum: 0,
      maximum: 1,
      step: 0.01,
      widget: 'number-stepper',
      group: '筛选阈值',
    },
    pct: {
      type: 'number',
      title: 'pct',
      description: '基因在目标细胞群中的表达占比阈值',
      default: 0.25,
      minimum: 0,
      maximum: 1,
      step: 0.05,
      widget: 'number-stepper',
      group: '筛选阈值',
    },
  },
  order: ['method', 'logfc', 'fdr', 'pct'],
};

const cellAnnotationSchema: ParamSchema = {
  type: 'object',
  properties: {
    organism: {
      type: 'string',
      title: 'Organism',
      description: '样本物种',
      enum: ['human', 'mouse'],
      default: 'human',
      group: '注释设置',
    },
    tissue: {
      type: 'string',
      title: 'Tissue type',
      description: '组织类型，用于后续注释筛选',
      enum: ['All', 'bone', 'breast', 'lung', 'pbmc'],
      default: 'All',
      group: '注释设置',
    },
    database: {
      type: 'string',
      title: 'Database',
      description: '自动细胞注释参考数据库',
      enum: ['PanglaoDB', 'CellTypist'],
      default: 'PanglaoDB',
      group: '注释设置',
    },
  },
  order: ['organism', 'tissue', 'database'],
};

const reportSchema: ParamSchema = {
  type: 'object',
  required: ['project_id', 'project_title', 'customer_unit', 'customer_name'],
  properties: {
    project_id: {
      type: 'string',
      title: '项目编号',
      description: '报告中展示的项目编号',
      default: '',
      group: '报告信息',
      required: true,
    },
    project_title: {
      type: 'string',
      title: '项目名称',
      description: '报告标题',
      default: '',
      group: '报告信息',
      required: true,
    },
    customer_unit: {
      type: 'string',
      title: '客户单位',
      description: '报告客户单位',
      default: '',
      group: '报告信息',
      required: true,
    },
    customer_name: {
      type: 'string',
      title: '客户姓名',
      description: '报告客户姓名',
      default: '',
      group: '报告信息',
      required: true,
    },
  },
  order: ['project_id', 'project_title', 'customer_unit', 'customer_name'],
};

export const STEP_DEFINITIONS: Record<StepType, StepDefinition> = {
  data_load: {
    stepType: 'data_load',
    displayName: '数据导入',
    description: '选择单细胞 CellRanger 输出结果，维护样本分组，可配置自定义 QC 基因集并同步生成原始 QC 结果',
    icon: 'lucide:database',
    paramSchema: dataLoadSchema,
  },
  cell_filter: {
    stepType: 'cell_filter',
    displayName: '细胞过滤',
    description: '按基础 QC 指标、可选自定义基因集比例和双细胞比例过滤低质量细胞',
    icon: 'lucide:filter',
    paramSchema: cellFilterSchema,
  },
  cluster: {
    stepType: 'cluster',
    displayName: '降维聚类',
    description: '标准化、高变基因筛选、PCA、UMAP 和图聚类',
    icon: 'lucide:scatter-chart',
    paramSchema: clusterSchema,
  },
  marker_gene: {
    stepType: 'marker_gene',
    displayName: 'Marker Gene',
    description: '识别每个 cluster 的特征差异表达基因',
    icon: 'lucide:dna',
    paramSchema: markerGeneSchema,
  },
  cell_annotation: {
    stepType: 'cell_annotation',
    displayName: '细胞注释',
    description: '基于 PanglaoDB 或 CellTypist 完成自动注释，并支持后续人工修订',
    icon: 'lucide:tags',
    paramSchema: cellAnnotationSchema,
  },
  report: {
    stepType: 'report',
    displayName: '报告生成',
    description: '汇总分析结果，生成 HTML 报告和结果压缩包',
    icon: 'lucide:file-text',
    paramSchema: reportSchema,
  },
};

export function getStepSchema(stepType: StepType): ParamSchema {
  return STEP_DEFINITIONS[stepType]?.paramSchema || dataLoadSchema;
}

export function getStepDefinition(stepType: StepType): StepDefinition {
  return STEP_DEFINITIONS[stepType] || STEP_DEFINITIONS.data_load;
}

const DEFAULT_CELLTYPIST_MODELS: Record<string, string[]> = {
  human: ['Immune_All_High.pkl'],
  mouse: ['Adult_Mouse_Gut.pkl'],
};

export function getCellTypistModelsForOrganism(
  organism: string,
  remoteSchemas?: null | StepSchemasResponse,
): string[] {
  const normalized = String(organism || 'human').toLowerCase();
  const remoteModels = (remoteSchemas?.celltypist_models || [])
    .filter((item: CellTypistModelItem) => {
      const org = String(item.organism || '').toLowerCase();
      return !org || org === 'all' || org === normalized;
    })
    .map((item) => item.filename || item.id)
    .filter(Boolean);
  if (remoteModels.length > 0) {
    return Array.from(new Set(remoteModels));
  }
  return DEFAULT_CELLTYPIST_MODELS[normalized] || DEFAULT_CELLTYPIST_MODELS.human!;
}

/**
 * 将后端权威步骤参数边界（minimum/maximum/default/enum）合并到本地 UI Schema 中
 */
export function mergeStepSchemaWithRemote(
  stepType: StepType,
  remoteSchemas?: null | StepSchemasResponse,
): ParamSchema {
  const local = getStepSchema(stepType);
  const remoteStep = remoteSchemas?.steps?.[stepType] as
    | { properties?: Record<string, Record<string, unknown>> }
    | undefined;
  const remoteProps = remoteStep?.properties;
  if (!remoteProps || !local.properties) return local;

  const mergedProperties: ParamSchema['properties'] = {};
  for (const [key, localProp] of Object.entries(local.properties)) {
    const remoteProp = remoteProps[key];
    if (!remoteProp) {
      mergedProperties[key] = localProp;
      continue;
    }
    mergedProperties[key] = {
      ...localProp,
      ...(typeof remoteProp.minimum === 'number'
        ? { minimum: remoteProp.minimum }
        : {}),
      ...(typeof remoteProp.maximum === 'number'
        ? { maximum: remoteProp.maximum }
        : {}),
      ...(remoteProp.default !== undefined ? { default: remoteProp.default } : {}),
      ...(Array.isArray(remoteProp.enum) && remoteProp.enum.length > 0
        ? { enum: remoteProp.enum.map(String) }
        : {}),
    };
  }
  return {
    ...local,
    properties: mergedProperties,
  };
}
