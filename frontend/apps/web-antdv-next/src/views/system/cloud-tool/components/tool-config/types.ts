import type { AnalysisTool, CloudToolUpdateParams } from '#/api/analysis-tools';

export interface BasicInfoState {
  env_config: Record<string, any>;
  env_type: string;
  guide_doc: string;
  is_long_running: boolean;
  runner_type: string;
  script_path: string;
  video_url: string;
}

export interface ExampleItem {
  description: string;
  fileName?: string;
  key: string;
  name: string;
  uploading?: boolean;
  url: string;
}

export interface InputFileItem {
  extensions: string;
  key: string;
  label: string;
  required: boolean;
}

export interface ParamItem {
  default: string;
  depends_on?: string;
  deprecated?: boolean;
  description: string;
  disabledEnum?: string;
  enum: string;
  extra?: Record<string, unknown>;
  fileKey?: string;
  format?: string;
  group: string;
  key: string;
  maximum?: number;
  minimum?: number;
  required: boolean;
  required_when?: string;
  step?: number;
  title: string;
  typeWidget: [string, string];
}

export interface OutputItem {
  key: string;
  path: string;
  required?: boolean;
  title: string;
  type: 'download' | 'echarts' | 'image' | 'pdf' | 'table';
  visible?: boolean;
}

export const envTypeOptions = [
  { label: 'system', value: 'system' },
  { label: 'conda', value: 'conda' },
  { label: 'sif', value: 'sif' },
  { label: 'docker', value: 'docker' },
];

export const typeWidgetOptions = [
  {
    value: 'string',
    label: '字符串 (string)',
    children: [
      { value: 'text', label: '单行文本' },
      { value: 'textarea', label: '多行文本' },
      { value: 'select', label: '下拉选择' },
      { value: 'multi-select', label: '多选下拉' },
      { value: 'palette_select', label: '调色板选择器' },
      { value: 'color', label: '颜色选择器' },
      { value: 'column_select', label: '列选择器' },
      { value: 'metadata_column_select', label: 'Metadata列选择（自动联动）' },
      { value: 'metadata_value_select', label: 'Metadata值选择（依赖联动）' },
    ],
  },
  {
    value: 'number',
    label: '数值 (number)',
    children: [
      { value: 'number', label: '数字输入' },
      { value: 'slider', label: '滑块' },
      { value: 'number-stepper', label: '小数步进器' },
    ],
  },
  {
    value: 'integer',
    label: '整数 (integer)',
    children: [
      { value: 'int', label: '整数输入' },
      { value: 'slider', label: '滑块' },
      { value: 'integer-stepper', label: '整数步进器' },
    ],
  },
  {
    value: 'boolean',
    label: '布尔 (boolean)',
    children: [{ value: 'switch', label: '开关' }],
  },
];

const KNOWN_PARAM_KEYS = new Set([
  'default',
  'depends_on',
  'deprecated',
  'description',
  'disabledEnum',
  'enum',
  'fileKey',
  'format',
  'group',
  'maximum',
  'minimum',
  'required',
  'required_when',
  'step',
  'title',
  'type',
  'widget',
]);

export function joinConfigList(value: unknown): string {
  if (Array.isArray(value)) {
    return value
      .map((item) => String(item).trim())
      .filter(Boolean)
      .join(', ');
  }
  if (typeof value === 'string') {
    return value;
  }
  return '';
}

export function splitConfigList(value: unknown): string[] {
  if (Array.isArray(value)) {
    return value.map((item) => String(item).trim()).filter(Boolean);
  }
  if (typeof value === 'string') {
    return value
      .split(',')
      .map((item) => item.trim())
      .filter(Boolean);
  }
  return [];
}

function inferWidget(prop: Record<string, any>): string {
  if (prop.widget) return prop.widget;
  if (prop.format === 'color') return 'color';
  if (prop.enum) return 'select';
  if (prop.type === 'boolean') return 'switch';
  if (prop.type === 'integer') return 'int';
  if (prop.type === 'number') return 'number';
  return 'text';
}

export function parseToolToConfigState(tool: AnalysisTool) {
  const basicInfo: BasicInfoState = {
    runner_type: tool.runner_type || 'r_script',
    script_path: tool.script_path || '',
    guide_doc: tool.guide_doc || '',
    video_url: tool.video_url || '',
    env_type: tool.env_type === 'singularity' ? 'sif' : tool.env_type || '',
    env_config: tool.env_config ? { ...tool.env_config } : {},
    is_long_running: (tool as any).is_long_running || false,
  };

  const exampleItems: ExampleItem[] = (tool.example_data || []).map(
    (e: any) => ({
      key: e.key || '',
      name: e.name || '',
      url: e.url || '',
      description: e.description || '',
    }),
  );

  const inputSchema = tool.input_schema as null | { files?: any[] };
  const inputFiles: InputFileItem[] = (inputSchema?.files || []).map(
    (f: any) => ({
      key: f.key || '',
      label: f.label || '',
      required: Boolean(f.required),
      extensions: joinConfigList(f.extensions),
    }),
  );

  const paramSchema = tool.param_schema as {
    order?: string[];
    properties?: Record<string, any>;
  } | null;
  const paramItems: ParamItem[] = [];
  if (paramSchema?.properties) {
    const allKeys = Object.keys(paramSchema.properties);
    const orderedKeys = paramSchema.order
      ? [
          ...paramSchema.order.filter((k) => allKeys.includes(k)),
          ...allKeys.filter((k) => !paramSchema.order!.includes(k)),
        ]
      : allKeys;

    for (const key of orderedKeys) {
      const p = paramSchema.properties[key] || {};
      const extra: Record<string, unknown> = {};
      for (const [k, v] of Object.entries(p)) {
        if (!KNOWN_PARAM_KEYS.has(k)) {
          extra[k] = v;
        }
      }
      paramItems.push({
        key,
        typeWidget: [p.type || 'string', inferWidget(p)],
        title: p.title || key,
        description: p.description || '',
        default: p.default === undefined || p.default === null ? '' : String(p.default),
        enum: joinConfigList(p.enum),
        disabledEnum: joinConfigList(p.disabledEnum),
        fileKey: p.fileKey || '',
        required: Boolean(p.required),
        required_when: p.required_when,
        deprecated: p.deprecated,
        minimum: p.minimum,
        maximum: p.maximum,
        step: p.step,
        group: p.group || '通用参数',
        format: p.format,
        depends_on: p.depends_on,
        extra: Object.keys(extra).length > 0 ? extra : undefined,
      });
    }
  }

  const outputConfig = tool.output_config as null | {
    outputs?: any[];
    required_any?: string[][];
  };
  const outputRequiredAny: string[][] = outputConfig?.required_any || [];
  const outputItems: OutputItem[] = (outputConfig?.outputs || []).map(
    (o: any) => ({
      key: o.key || '',
      path: o.path || '',
      type: o.type === 'file' ? 'download' : o.type || 'echarts',
      required: o.required,
      title: o.title || '',
      ...(o.visible === undefined ? {} : { visible: Boolean(o.visible) }),
    }),
  );

  return {
    basicInfo,
    exampleItems,
    inputFiles,
    outputItems,
    outputRequiredAny,
    paramItems,
  };
}

export function buildToolUpdatePayload(state: {
  basicInfo: BasicInfoState;
  exampleItems: ExampleItem[];
  inputFiles: InputFileItem[];
  outputItems: OutputItem[];
  outputRequiredAny: string[][];
  paramItems: ParamItem[];
}): CloudToolUpdateParams {
  const input_schema = {
    files: state.inputFiles.map((f) => ({
      key: f.key,
      label: f.label,
      required: f.required,
      extensions: splitConfigList(f.extensions),
    })),
  };

  const properties: Record<string, any> = {};
  const order: string[] = [];
  for (const p of state.paramItems) {
    const typeWidget = Array.isArray(p.typeWidget)
      ? p.typeWidget
      : ['string', 'text'];
    const [type, widget] = typeWidget;

    if (!p.key || p.key.trim() === '') {
      continue;
    }

    const prop: Record<string, any> = {
      ...(p.extra || {}),
      type: type || 'string',
      title: p.title || p.key,
    };
    if (p.required) prop.required = true;
    if (widget && widget !== 'text') prop.widget = widget;
    if (widget === 'color') prop.format = 'color';
    if (p.group) prop.group = p.group;
    if (p.default !== undefined && p.default !== '') {
      if (type === 'integer' || type === 'number') {
        prop.default = Number(p.default);
      } else if (type === 'boolean') {
        prop.default = String(p.default) === 'true';
      } else {
        prop.default = p.default;
      }
    }
    const enumValues = splitConfigList(p.enum);
    if (enumValues.length > 0) {
      prop.enum = enumValues;
    }
    const disabledEnumValues = splitConfigList(p.disabledEnum);
    if (disabledEnumValues.length > 0) {
      prop.disabledEnum = disabledEnumValues;
    }
    if (p.fileKey && p.fileKey.trim() !== '') {
      prop.fileKey = p.fileKey.trim();
    }
    if (p.required_when) prop.required_when = p.required_when;
    if (p.deprecated) prop.deprecated = true;
    if (p.description) prop.description = p.description;
    if (p.minimum !== undefined) prop.minimum = p.minimum;
    if (p.maximum !== undefined) prop.maximum = p.maximum;
    if (p.step !== undefined) prop.step = p.step;
    if (p.depends_on) prop.depends_on = p.depends_on;

    properties[p.key] = prop;
    order.push(p.key);
  }

  const param_schema = { type: 'object', properties, order };

  const output_config = {
    required_any: state.outputRequiredAny,
    outputs: state.outputItems.map((o) => ({
      key: o.key,
      path: o.path,
      type: o.type,
      title: o.title,
      required: o.required,
      ...(o.visible === undefined ? {} : { visible: o.visible }),
    })),
  };

  const example_data = state.exampleItems.map((e) => {
    let url = e.url || '';
    if (url && !url.startsWith('/')) {
      url = `/api/v1/sys/analysis-tools/tools/data/${url}`;
    }
    return {
      key: e.key,
      name: e.name,
      url,
      description: e.description,
    };
  });

  return {
    ...state.basicInfo,
    env_type: state.basicInfo.env_type || null,
    env_config:
      Object.keys(state.basicInfo.env_config || {}).length > 0
        ? state.basicInfo.env_config
        : null,
    is_long_running: state.basicInfo.is_long_running || false,
    input_schema,
    param_schema,
    output_config,
    example_data: example_data.length > 0 ? example_data : null,
  };
}
