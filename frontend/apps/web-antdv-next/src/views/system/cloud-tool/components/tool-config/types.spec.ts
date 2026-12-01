import { describe, expect, it } from 'vitest';

import { buildToolUpdatePayload, parseToolToConfigState } from './types';

describe('tool-config schema round-trip', () => {
  it('preserves fileKey, disabledEnum, depends_on, required_when and unknown fields on save', () => {
    const tool = {
      id: 10,
      title: 'Test Tool',
      runner_type: 'r_script',
      script_path: 'scripts/test.R',
      input_schema: {
        files: [
          {
            key: 'matrix',
            label: '表达矩阵',
            required: true,
            extensions: ['.csv', '.tsv'],
          },
        ],
      },
      param_schema: {
        type: 'object',
        order: ['group_col', 'method', 'celltype'],
        properties: {
          group_col: {
            type: 'string',
            widget: 'column_select',
            title: '分组列',
            fileKey: 'matrix',
            required: true,
          },
          method: {
            type: 'string',
            widget: 'select',
            title: '算法',
            enum: ['wilcox', 't-test', 'deseq2'],
            disabledEnum: ['deseq2'],
            default: 'wilcox',
            customHint: 'keep-me',
          },
          celltype: {
            type: 'string',
            widget: 'metadata_value_select',
            title: '细胞类型',
            depends_on: 'group_col',
            required_when: 'group_col',
          },
        },
      },
      output_config: {
        required_any: [['plot']],
        outputs: [
          { key: 'plot', path: 'out.png', type: 'image', title: '图' },
          {
            key: 'effective_parameters',
            path: 'effective_parameters.json',
            type: 'download',
            title: '实际参数',
            required: true,
            visible: false,
          },
        ],
      },
      example_data: null,
    } as any;

    const state = parseToolToConfigState(tool);
    const payload = buildToolUpdatePayload(state);
    const props = (payload.param_schema as any).properties;

    expect(props.group_col.fileKey).toBe('matrix');
    expect(props.method.disabledEnum).toEqual(['deseq2']);
    expect(props.method.customHint).toBe('keep-me');
    expect(props.celltype.depends_on).toBe('group_col');
    expect(props.celltype.required_when).toBe('group_col');
    expect((payload.param_schema as any).order).toEqual([
      'group_col',
      'method',
      'celltype',
    ]);
    expect((payload.output_config as any).outputs).toEqual([
      {
        key: 'plot',
        path: 'out.png',
        type: 'image',
        title: '图',
        required: undefined,
      },
      {
        key: 'effective_parameters',
        path: 'effective_parameters.json',
        type: 'download',
        title: '实际参数',
        required: true,
        visible: false,
      },
    ]);
  });
});
