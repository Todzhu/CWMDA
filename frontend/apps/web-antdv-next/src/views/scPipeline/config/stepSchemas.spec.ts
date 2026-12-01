import type { StepSchemasResponse } from '#/api/sc-pipeline';

import { describe, expect, it } from 'vitest';

import {
  getCellTypistModelsForOrganism,
  getStepSchema,
  mergeStepSchemaWithRemote,
} from './stepSchemas';

describe('scPipeline stepSchemas helpers', () => {
  it('merges authoritative remote bounds, defaults, and enums while preserving local UI metadata', () => {
    const remote: StepSchemasResponse = {
      aliases: {},
      steps: {
        cluster: {
          properties: {
            n_pcs: {
              default: 30,
              maximum: 80,
              minimum: 10,
            },
            cluster_method: {
              default: 'louvain',
              enum: ['leiden', 'louvain'],
            },
          },
        },
      },
      celltypist_models: [],
    };

    const merged = mergeStepSchemaWithRemote('cluster', remote);
    expect(merged.properties.n_pcs).toMatchObject({
      default: 30,
      group: '降维设置',
      maximum: 80,
      minimum: 10,
      widget: 'integer-stepper',
    });
    expect(merged.properties.cluster_method).toMatchObject({
      default: 'louvain',
      enum: ['leiden', 'louvain'],
      group: '聚类设置',
    });
    // Untouched properties remain intact
    expect(merged.properties.batch_effect?.disabledEnum).toEqual(['bbknn']);
    expect(merged.order).toEqual(getStepSchema('cluster').order);
  });

  it('returns the local schema untouched when remote schemas are absent', () => {
    const local = getStepSchema('cell_filter');
    expect(mergeStepSchemaWithRemote('cell_filter', null)).toBe(local);
    expect(mergeStepSchemaWithRemote('cell_filter', undefined)).toBe(local);
  });

  it('filters remote CellTypist models by organism and falls back to local defaults', () => {
    const remote: StepSchemasResponse = {
      aliases: {},
      steps: {},
      celltypist_models: [
        { filename: 'Immune_All_High.pkl', id: 'immune-high', organism: 'human', source: 'local', version: 'v2' },
        { filename: 'Immune_All_High.pkl', id: 'immune-dup', organism: 'human', source: 'local', version: 'v2' },
        { filename: 'Pan_Shared.pkl', id: 'pan-shared', organism: 'all', source: 'local', version: 'v1' },
        { filename: 'Mouse_Brain.pkl', id: 'mouse-brain', organism: 'mouse', source: 'local', version: 'v1' },
      ],
    };

    expect(getCellTypistModelsForOrganism('human', remote)).toEqual([
      'Immune_All_High.pkl',
      'Pan_Shared.pkl',
    ]);
    expect(getCellTypistModelsForOrganism('mouse', remote)).toEqual([
      'Pan_Shared.pkl',
      'Mouse_Brain.pkl',
    ]);
    expect(getCellTypistModelsForOrganism('mouse', null)).toEqual([
      'Adult_Mouse_Gut.pkl',
    ]);
    expect(
      getCellTypistModelsForOrganism('human', {
        aliases: {},
        steps: {},
        celltypist_models: [],
      }),
    ).toEqual(['Immune_All_High.pkl']);
  });
});
